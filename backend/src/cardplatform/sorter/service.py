"""The card sorter's side of the app: setups, runs, and the answer for each photo.

The machine (or a person with a phone) sends a photo and is told a bin. Everything is
written down, so a run can be checked, corrected and added to the collection afterwards.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cardplatform.collection.store import CollectionStore
from cardplatform.config import Settings
from cardplatform.config import settings as default_settings
from cardplatform.db.models import (
    Card,
    CollectionItem,
    PriceSnapshot,
    SortedCard,
    SortRun,
    SortSetup,
)
from cardplatform.prices.service import PriceService
from cardplatform.recognition.types import RecognitionResult
from cardplatform.sorter.rules import CHECK_ME, Bin, Facts, Placed, needs_price, place

log = logging.getLogger(__name__)

_PRICE_GOOD_FOR = timedelta(days=7)
_PHOTO_SIZE = (900, 900)
_PHOTO_NAME = re.compile(r"[0-9a-f]{32}\.jpg")


class Refused(Exception):
    """The request makes sense but cannot be done now. The message is for the owner."""


class SorterService:
    def __init__(self, session: Session, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or default_settings
        self.prices = PriceService(session)

    # -- setups ------------------------------------------------------------

    def setups(self) -> list[SortSetup]:
        return list(self.session.scalars(select(SortSetup).order_by(SortSetup.id)).all())

    def save_setup(self, name: str, bins: list[Bin], setup_id: int | None = None) -> SortSetup:
        setup = SortSetup() if setup_id is None else self._get(SortSetup, setup_id)
        setup.name = name
        setup.bins = [b.model_dump() for b in bins]
        self.session.add(setup)
        self.session.commit()
        return setup

    def delete_setup(self, setup_id: int) -> None:
        self.session.delete(self._get(SortSetup, setup_id))
        self.session.commit()

    # -- runs --------------------------------------------------------------

    def start(self, setup_id: int) -> SortRun:
        setup = self._get(SortSetup, setup_id)
        run = SortRun(name=setup.name, bins=setup.bins)
        self.session.add(run)
        self.session.commit()
        return run

    def finish(self, run_id: int) -> SortRun:
        run = self.run(run_id)
        if run.finished_at is None:
            run.finished_at = datetime.now(timezone.utc)
            self.session.commit()
        return run

    def run(self, run_id: int) -> SortRun:
        return self._get(SortRun, run_id)

    def run_of(self, sorted_id: int) -> SortRun:
        return self.run(self._get(SortedCard, sorted_id).run_id)

    def runs(self, limit: int = 30) -> list[SortRun]:
        return list(
            self.session.scalars(select(SortRun).order_by(SortRun.id.desc()).limit(limit)).all()
        )

    def cards(self, run_id: int) -> list[SortedCard]:
        """Newest first."""
        return list(
            self.session.scalars(
                select(SortedCard).where(SortedCard.run_id == run_id).order_by(SortedCard.id.desc())
            ).all()
        )

    def counts(self, run_ids: list[int]) -> dict[int, dict[int, int]]:
        """Cards per bin, per run."""
        rows = self.session.execute(
            select(SortedCard.run_id, SortedCard.bin, func.count())
            .where(SortedCard.run_id.in_(run_ids))
            .group_by(SortedCard.run_id, SortedCard.bin)
        ).all()
        out: dict[int, dict[int, int]] = {i: {} for i in run_ids}
        for run_id, number, count in rows:
            out[run_id][number] = count
        return out

    # -- one card ----------------------------------------------------------

    def already(self, run_id: int, photo_id: str) -> SortedCard | None:
        return self.session.scalars(
            select(SortedCard).where(SortedCard.run_id == run_id, SortedCard.photo_id == photo_id)
        ).first()

    def photo(self, sorted_id: int) -> Path | None:
        name = self._get(SortedCard, sorted_id).image_path
        # Only names this app makes: a restored database could hold any path.
        if not name or not _PHOTO_NAME.fullmatch(name):
            return None
        path = self.settings.sorted_image_dir / name
        return path if path.is_file() else None

    def price_wanted(self, run: SortRun, card_id: str) -> bool:
        """Whether this run needs a price that is missing or more than a week old."""
        if not needs_price(_bins(run)):
            return False
        looked_up = self.session.scalar(
            select(func.max(PriceSnapshot.fetched_at)).where(
                PriceSnapshot.card_id == card_id, PriceSnapshot.source == "tcgplayer"
            )
        )
        known = [p.fetched_at for p in self.prices.listed(card_id)] + [looked_up]
        newest = max((at for at in known if at is not None), default=None)
        return newest is None or datetime.now(timezone.utc) - newest > _PRICE_GOOD_FOR

    def record(
        self,
        run: SortRun,
        photo_id: str,
        photo: Image.Image,
        result: RecognitionResult,
        problem: str | None,
    ) -> SortedCard:
        """Decide the bin for a photo and write it down. `problem` says why the scanner was
        unsure, when it knows."""
        card = self.session.get(Card, result.card_id) if result.card_id else None
        row = SortedCard(
            run_id=run.id,
            photo_id=photo_id,
            scanned_card_id=card.id if card else None,
            candidates=[c.card_id for c in result.candidates],
        )
        if card is None:
            row.bin = CHECK_ME
            row.reason = "no_card" if result.status == "not_found" else problem or "unsure"
        else:
            self._decide(run, row, card, None)
        row.first_bin = row.bin
        row.image_path = self._keep_photo(photo)
        self.session.add(row)
        self.session.commit()
        return row

    def sent_to_check(self, run_id: int, photo_id: str, why: str) -> bool:
        """The machine put this card in "check me" on its own. False while the photo isn't known here:
        it may still be looked at."""
        row = self.already(run_id, photo_id)
        if row is None:
            return False
        # What the owner said since, or why the app itself was unsure, is worth more.
        if row.bin != CHECK_ME and not row.settled:
            row.bin, row.reason = CHECK_ME, f"machine_{why}"
            self.session.commit()
        return True

    def settle(self, sorted_id: int, card_id: str, variant: str | None) -> SortedCard:
        """The owner says which card, or which printing, this is."""
        row = self._get(SortedCard, sorted_id)
        if row.item_id is not None:
            raise Refused("This card is already in your collection. Change it there.")
        card = self._get(Card, card_id)
        if variant not in (None, "normal") and variant not in self.prices.printings(card_id):
            raise Refused("That card has no such printing.")
        self._decide(self.run(row.run_id), row, card, variant)
        row.settled = True
        self.session.commit()
        return row

    def printings(self, card_id: str) -> dict[str, PriceSnapshot | None]:
        """Every printing the card could be, with its newest price."""
        listed = sorted(self.prices.printings(card_id)) or ["normal"]
        return {v: self.prices.latest_price(card_id, v) for v in listed}

    def _decide(self, run: SortRun, row: SortedCard, card: Card, variant: str | None) -> None:
        printings = self.printings(card.id)
        if variant is not None:
            printings = {variant: self.prices.latest_price(card.id, variant)}
        worth = {v: p.market if p else None for v, p in printings.items()}
        if variant is None and (other := self.prices.other_version(card.id)):
            # A photo does not tell a ball pattern from the plain card either.
            worth["another version"] = other
        placed: Placed = place(
            _bins(run),
            Facts(card.set_id, card.supertype, card.types, self._owned(run, card.id, row.id)),
            worth,
        )
        # With several printings and none named, the plain one stands for the card: it is
        # what the card would be saved as.
        price = self.prices.latest_price(card.id, variant or "normal")
        row.card_id, row.variant = card.id, variant
        row.bin, row.reason = placed.bin, placed.reason
        row.price = price.market if price else None
        row.price_updated_at = price.source_updated_at if price else None

    def _owned(self, run: SortRun, card_id: str, but_not: int | None) -> bool:
        held = select(CollectionItem.id).where(CollectionItem.card_id == card_id)
        if self.session.scalars(held.limit(1)).first() is not None:
            return True
        # The first copy in a stack is the one to keep; the next ones are doubles.
        keeps = [n for n, b in enumerate(_bins(run), start=1) if b.not_owned]
        earlier = select(SortedCard.id).where(
            SortedCard.run_id == run.id, SortedCard.card_id == card_id, SortedCard.bin.in_(keeps)
        )
        if but_not is not None:
            earlier = earlier.where(SortedCard.id != but_not)
        return self.session.scalars(earlier.limit(1)).first() is not None

    def _keep_photo(self, photo: Image.Image) -> str | None:
        try:
            folder = self.settings.sorted_image_dir
            folder.mkdir(parents=True, exist_ok=True)
            small = photo.copy()
            small.thumbnail(_PHOTO_SIZE)
            name = f"{uuid.uuid4().hex}.jpg"
            small.save(folder / name, "JPEG", quality=82)
            return name
        except OSError:
            log.warning("a sorter photo was not kept", exc_info=True)
            return None

    # -- into the collection -------------------------------------------------

    def collect(self, run_id: int, bins: list[int] | None = None) -> int:
        """Add the run's known cards to the collection, each once however often this is
        called. Returns how many were added."""
        self.run(run_id)
        store = CollectionStore(self.session)
        added = 0
        for row in reversed(self.cards(run_id)):
            if row.card_id is None or row.item_id is not None:
                continue
            if bins is not None and row.bin not in bins:
                continue
            row.item_id = store.add(row.card_id, variant=row.variant or "normal").id
            self.session.commit()
            added += 1
        return added

    def uncollect(self, run_id: int) -> int:
        """Take this run's cards out of the collection again. A row that is gone, or is now
        another card or printing, is left alone."""
        self.run(run_id)
        store = CollectionStore(self.session)
        removed = 0
        for row in self.cards(run_id):
            if row.item_id is None:
                continue
            item = self.session.get(CollectionItem, row.item_id)
            row.item_id = None
            if item and (item.card_id, item.variant) == (row.card_id, row.variant or "normal"):
                store.remove_item(item.id, 1)
                removed += 1
            self.session.commit()
        return removed

    def _get(self, model, key):
        found = self.session.get(model, key)
        if found is None:
            raise LookupError(f"unknown {model.__tablename__}: {key!r}")
        return found


def _bins(run: SortRun) -> list[Bin]:
    return [Bin.model_validate(b) for b in run.bins]
