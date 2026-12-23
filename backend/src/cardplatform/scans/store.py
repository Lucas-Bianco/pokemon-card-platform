"""Persists recognition attempts so accuracy can be measured on real photographs.

Everything measured so far used degraded reference images. This store is how the
project finally learns what happens with a phone camera pointed at a physical card.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from cardplatform.config import Settings
from cardplatform.config import settings as default_settings
from cardplatform.db.models import Card, ScanLog


@dataclass(frozen=True)
class ScanAccuracy:
    """Precision and coverage, reported separately and deliberately.

    A blended "accuracy" counts a declined `ambiguous` result as a wrong answer, which
    conflates refusing to guess with guessing wrong. Measured over 99 real scans, that
    blend read 74.4% for a pipeline that was right 29 out of 29 when it committed —
    and hid the real finding, which was that detection was failing, not recognition.

    precision = of the predictions a human checked, how many were right
    coverage  = of all scans, how many produced any answer at all
    """

    total: int
    answered: int
    predicted: int
    correct: int
    precision: float
    coverage: float
    by_status: dict[str, int]


class ScanStore:
    def __init__(self, session: Session, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or default_settings
        self.directory = self.settings.scan_image_dir
        self.directory.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        image_bytes: bytes,
        status: str,
        predicted_card_id: str | None = None,
        confidence: float | None = None,
        visual_margin: float | None = None,
        collector_number_read: str | None = None,
        rectified_path: str | None = None,
        variant: str | None = None,
        batch_id: str | None = None,
        batch_index: int | None = None,
    ) -> ScanLog:
        """Log ONE recognition attempt.

        `batch_id`/`batch_index` are for the bulk cataloger, which posts one card
        at a time (each cell settles independently, so a slow crop never blocks
        the others) and carries its own slot position. Stamping `batch_id` here
        is what keeps `accuracy()` honest: it counts one representative per
        batch, so a 9-card binder photo stays one scan in the baseline instead
        of nine. Both default to None — a genuine single-card scan is a
        singleton batch and stores NULL, as before.

        `record_batch` is the other shape: N results assembled server-side from
        one photo, written once. It is not this path — it would rewrite the
        photo per call and renumber `batch_index` from its own enumeration,
        discarding the index the caller actually measured.
        """
        # uuid rather than a counter: two scans in the same second must not collide,
        # and the filename should not depend on database state.
        name = f"{uuid.uuid4().hex}.png"
        (self.directory / name).write_bytes(image_bytes)

        scan = ScanLog(
            image_path=f"scans/{name}",
            predicted_card_id=predicted_card_id,
            status=status,
            confidence=confidence,
            visual_margin=visual_margin,
            collector_number_read=collector_number_read,
            rectified_path=rectified_path,
            variant=variant,
            batch_id=batch_id,
            batch_index=batch_index,
        )
        self.session.add(scan)
        self.session.commit()
        return scan

    def record_batch(
        self,
        image_bytes: bytes,
        batch_id: str,
        results: "list",
        variants: "list[str | None] | None" = None,
    ) -> list[ScanLog]:
        """Log N cards from one source photo (Phase 4). Writes the photo once; all N
        rows share image_path. Commits per row so a mid-batch failure keeps the audit
        trail. Logs every card including not_found."""
        name = f"{uuid.uuid4().hex}.png"
        (self.directory / name).write_bytes(image_bytes)
        image_path = f"scans/{name}"
        if variants is None:
            variants = [None for _ in results]
        scans: list[ScanLog] = []
        for idx, result in enumerate(results):
            scan = ScanLog(
                image_path=image_path,
                predicted_card_id=result.card_id,
                status=result.status,
                confidence=result.confidence,
                visual_margin=result.visual_margin,
                collector_number_read=result.ocr.collector_number if result.ocr else None,
                rectified_path=result.rectified_path,
                variant=variants[idx] if idx < len(variants) else None,
                batch_id=batch_id,
                batch_index=idx,
            )
            self.session.add(scan)
            self.session.commit()  # per-crop: durable
            scans.append(scan)
        return scans

    def get(self, scan_id: int) -> ScanLog | None:
        return self.session.get(ScanLog, scan_id)

    def confirm(self, scan_id: int) -> ScanLog | None:
        scan = self.get(scan_id)
        if scan is None:
            return None
        scan.confirmed = True
        self.session.commit()
        return scan

    def correct(self, scan_id: int, card_id: str) -> ScanLog | None:
        scan = self.get(scan_id)
        if scan is None:
            return None
        if self.session.get(Card, card_id) is None:
            raise ValueError(f"unknown card: {card_id}")
        # Naming the card the app had already predicted is a confirmation. Storing it as
        # a correction would count a right answer as a wrong one in `accuracy()`.
        scan.corrected_card_id = card_id if card_id != scan.predicted_card_id else None
        scan.confirmed = True
        self.session.commit()
        return scan

    def unreviewed(self) -> list[ScanLog]:
        """Single-card scans nobody has checked and whose photo still exists, oldest first.

        Bulk scans are left out: their stored photo is the whole binder page, so it
        cannot show which of the nine cards a row is about.
        """
        rows = self.session.scalars(
            select(ScanLog)
            .where(ScanLog.confirmed.is_(False), ScanLog.batch_id.is_(None))
            .order_by(ScanLog.id)
        ).all()
        return [r for r in rows if self.photo_path(r) is not None]

    def photo_path(self, scan: ScanLog) -> Path | None:
        """The stored photo, or None when it is gone or the row points outside the scan folder."""
        path = (self.settings.data_dir / scan.image_path).resolve()
        if not path.is_relative_to(self.directory.resolve()) or not path.is_file():
            return None
        return path

    def recent(self, limit: int = 50) -> list[ScanLog]:
        return list(
            self.session.scalars(
                select(ScanLog).order_by(ScanLog.created_at.desc(), ScanLog.id.desc()).limit(limit)
            ).all()
        )

    def accuracy(self) -> ScanAccuracy:
        rows = list(self.session.scalars(select(ScanLog)).all())
        # Batch-aware: one representative (first by id) per batch_id; NULL batch_id
        # rows are singleton batches (one each). N rows per bulk photo must not
        # inflate the 105-scan baseline. A NULL batch_id collapses to nothing —
        # each NULL-batch row is its own singleton batch keyed by its own id.
        seen: dict[object, ScanLog] = {}
        for row in sorted(rows, key=lambda r: r.id):
            key = row.batch_id if row.batch_id is not None else ("singleton", row.id)
            seen.setdefault(key, row)
        rep = list(seen.values())

        by_status: dict[str, int] = {}
        for row in rep:
            by_status[row.status] = by_status.get(row.status, 0) + 1

        answered = [r for r in rep if r.predicted_card_id is not None]
        # Only reviewed predictions are evidence; an unreviewed one is neither.
        predicted = [r for r in answered if r.confirmed]
        correct = [r for r in predicted if r.corrected_card_id is None]

        return ScanAccuracy(
            total=len(rep),
            answered=len(answered),
            predicted=len(predicted),
            correct=len(correct),
            precision=len(correct) / len(predicted) if predicted else 0.0,
            coverage=len(answered) / len(rep) if rep else 0.0,
            by_status=by_status,
        )
