"""Orchestrates the recognition pipeline: rectify, embed, search, OCR, fuse."""

from __future__ import annotations

import dataclasses
import logging
import uuid

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from cardplatform.config import Settings, settings as default_settings
from cardplatform.db.models import Card, CardSet
from cardplatform.grading.centering import CenteringResult, measure_centering
from cardplatform.recognition.advice import photo_problem
from cardplatform.recognition.detectors import detect_candidates
from cardplatform.recognition import second_look
from cardplatform.recognition.fusion import FusionConfig, fuse
from cardplatform.recognition.geometry import Match, flatten
from cardplatform.recognition.rectify import rectify_from_corners
from cardplatform.recognition.ocr import normalize_collector_number
from cardplatform.recognition.types import Candidate, OcrReading, RecognitionResult

logger = logging.getLogger(__name__)

_LOOK_AGAIN_TOP_K = 10
_SECOND_LOOK_CONFIDENCE = 0.95


def _around(image: Image.Image, quad: np.ndarray) -> Image.Image:
    """One card of a page with a little space around it, without its neighbours."""
    points = np.asarray(quad, dtype=float).reshape(-1, 2)
    margin = 0.04 * np.ptp(points, axis=0)
    left, top = np.maximum(points.min(axis=0) - margin, 0)
    right, bottom = np.minimum(points.max(axis=0) + margin, image.size)
    return image.crop((int(left), int(top), int(right), int(bottom)))


class RecognitionService:
    def __init__(
        self,
        session: Session,
        encoder,
        index,
        reader,
        settings: Settings | None = None,
        fusion_config: FusionConfig | None = None,
        verifier=None,
    ) -> None:
        self.session = session
        self.encoder = encoder
        self.index = index
        self.reader = reader
        self.settings = settings or default_settings
        self.fusion_config = fusion_config
        # Without one there is no second look, and the first look has the last word.
        self.verifier = verifier
        # Off when an old photo is only being looked at again: nothing new to keep.
        self.persist_crops = True

    def recognize(
        self,
        image: Image.Image,
        rectify: bool = True,
        corners: list[tuple[float, float]] | None = None,
    ) -> tuple[RecognitionResult, CenteringResult | None]:
        """Identify the card in `image`, and measure its centering.

        `rectify=False` is for callers that already rectified client-side (the Phase 1b
        PWA does this in WebAssembly for the live overlay).
        `corners` means the user placed them by hand — trust that over any detector.

        When detecting, every strategy's proposal is embedded and the best-matching crop
        wins. "Found a card-shaped quad" is not "found the card", and the strategies that
        recover the most frames are also the ones most able to return a plausible-looking
        crop of the wrong thing — so the arbiter is recognition itself, not detection
        confidence. Embedding costs 2.2 ms, so trying three is negligible; OCR costs
        about a second, so it runs only on the winner.
        """
        if not rectify:
            return self._recognize_crop(image)

        if corners is not None:
            crop = rectify_from_corners(
                image, np.array(corners, dtype="float32"), self.settings.rectified_size
            )
            return self._recognize_crop(crop)

        proposals = detect_candidates(image)
        if not proposals:
            logger.info("no card detected in frame by any strategy")
            # No crop was produced, so there is nothing to measure centering on.
            return self._look_again(
                image,
                (),
                RecognitionResult(
                    card_id=None,
                    confidence=0.0,
                    status="not_found",
                    candidates=(),
                    ocr=OcrReading(),
                    visual_margin=0.0,
                    photo_problem=photo_problem(image, is_card=False),
                ),
                None,
            )

        best_crop: Image.Image | None = None
        best_found: tuple = ()
        # -inf, not -1.0: a proposal whose search returns nothing scores -1.0, which
        # would fail to beat a -1.0 floor and leave the winning crop unset. A card was
        # still detected, so the crop it produced is what OCR must see.
        best_score = float("-inf")
        best_name = ""
        for name, quad in proposals:
            crop = rectify_from_corners(image, quad, self.settings.rectified_size)
            found = tuple(
                self.index.search(
                    self.encoder.embed(crop), top_k=self.settings.visual_top_k
                )
            )
            score = found[0].visual_score if found else -1.0
            if score > best_score:
                best_score, best_crop, best_found, best_name = score, crop, found, name

        logger.info(
            "detection strategy %r won with visual score %.3f", best_name, best_score
        )
        return self._answer(image, best_crop, best_found)

    def recognize_cut_out(self, card: Image.Image) -> RecognitionResult:
        """One card that the sorting machine already cut out: standing, filling the picture to
        within a few millimeters. It may be upside down. No outline is looked for."""
        crop = card.convert("RGB").resize(self.settings.rectified_size, Image.Resampling.LANCZOS)
        scores: dict[str, float] = {}
        for vector in self.encoder.embed_many([crop, crop.rotate(180)]):
            for c in self.index.search(vector, top_k=self.settings.visual_top_k):
                scores[c.card_id] = max(scores.get(c.card_id, 0.0), c.visual_score)
        # Both ways up were tried; the wrong one only finds cards that look less alike.
        best = sorted(scores, key=lambda i: -scores[i])[: self.settings.visual_top_k]
        return self._answer(card, crop, tuple(Candidate(i, scores[i]) for i in best))[0]

    def _answer(
        self, photo: Image.Image, crop: Image.Image, found: tuple[Candidate, ...]
    ) -> tuple[RecognitionResult, CenteringResult | None]:
        """The card in `photo`, given its straightened `crop` and what that looks like."""
        # The picture first: it is quick, and it says exactly where the number is, so
        # one reading is usually enough.
        matches = self._compare(photo, found)
        if matches and matches[0].points >= second_look.CLEAR_POINTS:
            settled = self._settle(photo, matches, {c.card_id: c.visual_score for c in found})
            if settled.status == "confident":
                return settled, measure_centering(crop)
        first, centering = self._fuse_for(crop, found)
        return self._look_again(photo, found, first, centering, matches)

    def _compare(self, photo: Image.Image, found: tuple[Candidate, ...]) -> list[Match]:
        if self.verifier is None or not found:
            return []
        return self.verifier.compare(photo, [c.card_id for c in found])

    def _look_again(
        self,
        photo: Image.Image,
        found: tuple[Candidate, ...],
        first: RecognitionResult,
        centering: CenteringResult | None,
        matches: list[Match] | None = None,
    ) -> tuple[RecognitionResult, CenteringResult | None]:
        """Check what the first look could not prove against the official pictures.

        A result that a printed number already backs is left alone. One that rests on
        likeness alone must hold up here, or it becomes a question.
        """
        if self.verifier is None or self._number_agrees(first):
            return first, centering
        scores = {c.card_id: c.visual_score for c in found}
        if matches is None:
            matches = self._compare(photo, found)
        if not matches or matches[0].points < second_look.CLEAR_POINTS:
            areas = [photo.crop(box).resize((240, 336)) for box in second_look.windows(*photo.size)]
            areas += [area.rotate(180) for area in areas]
            more: dict[str, float] = {}
            for vector in self.encoder.embed_many(areas):
                for c in self.index.search(vector, top_k=_LOOK_AGAIN_TOP_K):
                    more[c.card_id] = max(more.get(c.card_id, 0.0), c.visual_score)
            new = [i for i in sorted(more, key=lambda i: -more[i]) if i not in scores][:15]
            scores.update({i: more[i] for i in new})
            matches = sorted(
                matches + self.verifier.compare(photo, new), key=lambda m: -m.points
            )
        if not matches or matches[0].points < second_look.LIKELY_POINTS:
            if first.status == "confident" and self.verifier.has_picture(first.card_id):
                return dataclasses.replace(
                    first,
                    card_id=None,
                    status="ambiguous",
                    confidence=float(first.candidates[0].visual_score),
                ), centering
            return first, centering

        return self._settle(photo, matches, scores, first), centering

    def _settle(
        self,
        photo: Image.Image,
        matches: list[Match],
        scores: dict[str, float],
        first: RecognitionResult | None = None,
    ) -> RecognitionResult:
        """The answer from pictures that fit. `matches[0]` has LIKELY_POINTS or more."""
        facts = self._facts([m.card_id for m in matches])
        matches = [m for m in matches if m.card_id in facts]
        crop = flatten(photo, matches[0].corners, self.settings.rectified_size)
        look = second_look.decide(matches, facts, crop, self.reader, self._namesakes)
        earlier = [c.card_id for c in first.candidates] if first else [m.card_id for m in matches]
        order = [*look.likely, *(i for i in earlier if i not in look.likely)]
        rectified_path = first.rectified_path if first else None
        # Unsettled on the first try, the scan is looked at again; keep one picture only.
        if rectified_path is None and self.persist_crops and (look.card_id or first):
            rectified_path = self._persist_rectified_crop(crop)
        read_now = first is None or look.reading.collector_number is not None
        ranked = sorted(scores.values(), reverse=True) + [0.0, 0.0]
        return RecognitionResult(
            card_id=look.card_id,
            confidence=_SECOND_LOOK_CONFIDENCE if look.card_id else float(scores[order[0]]),
            status="confident" if look.card_id else "ambiguous",
            candidates=tuple(
                Candidate(i, scores.get(i, 0.0)) for i in order[: self.settings.visual_top_k]
            ),
            ocr=look.reading if read_now else first.ocr,
            visual_margin=first.visual_margin if first else ranked[0] - ranked[1],
            rectified_path=rectified_path,
            photo_problem=None
            if look.card_id
            else photo_problem(crop) or ("unread" if look.unread else None),
        )

    def _number_agrees(self, result: RecognitionResult) -> bool:
        if result.status != "confident" or result.ocr.collector_number is None:
            return False
        number = self._collector_numbers([result.card_id]).get(result.card_id)
        return normalize_collector_number(number) == normalize_collector_number(
            result.ocr.collector_number
        )

    def _facts(self, card_ids: list[str]) -> dict[str, second_look.Facts]:
        return self._facts_where(Card.id.in_(card_ids))

    def _namesakes(self, name: str) -> list[second_look.Facts]:
        return list(self._facts_where(Card.name == name).values())

    def _facts_where(self, condition) -> dict[str, second_look.Facts]:
        rows = self.session.execute(
            select(Card.id, Card.set_id, Card.name, Card.number, CardSet.printed_total)
            .join(CardSet, CardSet.id == Card.set_id)
            .where(condition)
        ).all()
        # The other promo sets keep the whole code as the number ("SM88").
        return {
            card_id: second_look.Facts(
                name, number, total, f"SVP{number}" if set_id == "svp" else None
            )
            for card_id, set_id, name, number, total in rows
        }

    def recognize_many(
        self,
        image: Image.Image,
        quads: list[np.ndarray],
    ) -> list[tuple[np.ndarray, RecognitionResult, CenteringResult | None]]:
        """Recognize every quad in one image (Phase 4 bulk cataloger).

        Detection has already run (these are the N kept quads). They are embedded in one
        call, then each card is settled exactly like a single scan, one after another: the
        comparing already uses every core. Reading the cards side by side needed copies of
        the text engine, which cannot be copied once loaded, and was twice as slow.
        Recognition is the arbiter: geometry never auto-promotes a quad to a card.

        Returns one (quad, result, centering) per input quad, in input order.
        """
        if not quads:
            return []

        crops = [
            rectify_from_corners(image, quad, self.settings.rectified_size) for quad in quads
        ]
        answers = []
        for quad, crop, vector in zip(quads, crops, self.encoder.embed_many(crops)):
            found = tuple(self.index.search(vector, top_k=self.settings.visual_top_k))
            answers.append((quad, *self._answer(_around(image, quad), crop, found)))
        return answers

    def _recognize_crop(
        self, crop: Image.Image
    ) -> tuple[RecognitionResult, CenteringResult | None]:
        found = tuple(
            self.index.search(self.encoder.embed(crop), top_k=self.settings.visual_top_k)
        )
        return self._look_again(crop, found, *self._fuse_for(crop, found))

    def _fuse_for(
        self, crop: Image.Image, found: tuple
    ) -> tuple[RecognitionResult, CenteringResult | None]:
        catalog_numbers = self._collector_numbers([c.card_id for c in found])
        # Drop index entries the catalog no longer knows about.
        candidates = tuple(c for c in found if c.card_id in catalog_numbers)

        if len(candidates) != len(found):
            # Should be unreachable: the index is built from the catalog and the loader
            # never deletes. Log loudly anyway — dropping the top candidate lets the
            # runner-up be scored against an empty field, which can turn a weak match
            # into a "confident" one. A stale index needs rebuilding, not tolerating.
            stale = [c.card_id for c in found if c.card_id not in catalog_numbers]
            logger.warning(
                "index returned %d card(s) absent from the catalog (%s); "
                "rebuild the index with 'cardplatform build-index'",
                len(stale),
                ", ".join(stale),
            )

        reading = self.reader.read(crop)
        result = fuse(candidates, reading, catalog_numbers, config=self.fusion_config)
        # The rectified crop is the canonical input Phase 3's grader needs, and the
        # only signal worth re-measuring centering on. Persist it once, here, on the
        # winning crop — the not_found path with no proposals returns before this and
        # keeps rectified_path=None. Fail-soft: a save error never breaks recognition.
        rectified_path = (
            self._persist_rectified_crop(crop)
            if self.persist_crops and result.status != "not_found"
            else None
        )
        result = dataclasses.replace(
            result,
            rectified_path=rectified_path,
            photo_problem=None if result.status == "confident" else photo_problem(crop),
        )
        # Measured once, on the winning crop only — the losing proposals were never
        # the card, so measuring them would be pure waste.
        return result, measure_centering(crop)

    def _persist_rectified_crop(self, crop: Image.Image) -> str | None:
        """Write the rectified crop to the configured dir, returning its relative path.

        Returns None on any error so the caller can continue without a persisted crop
        rather than failing the scan. The relative path mirrors `scan_logs.image_path`'s
        `"scans/{name}"` convention so the same `data_dir / path` resolution works.
        """
        try:
            directory = self.settings.rectified_image_dir
            directory.mkdir(parents=True, exist_ok=True)
            name = f"{uuid.uuid4().hex}.png"
            crop.save(directory / name, "PNG", compress_level=1)
            return f"rectified/{name}"
        except Exception:
            logger.warning("failed to persist rectified crop", exc_info=True)
            return None

    def _collector_numbers(self, card_ids: list[str]) -> dict[str, str]:
        if not card_ids:
            return {}
        rows = self.session.execute(
            select(Card.id, Card.number).where(Card.id.in_(card_ids))
        ).all()
        return {card_id: number for card_id, number in rows}
