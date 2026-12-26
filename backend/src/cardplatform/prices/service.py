"""Writes price snapshots and answers latest-price queries.

Snapshots are immutable and deduplicated on the source's own updatedAt stamp, so
re-running a refresh does not inflate history with identical rows.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from cardplatform.db.models import CatalogPrice, PriceSnapshot
from cardplatform.prices.provider import PriceProvider


class PriceService:
    def __init__(self, session: Session, provider: PriceProvider | None = None) -> None:
        # provider is optional so read-only consumers (e.g. collection valuation) can
        # construct the service just for latest_price without wiring up a fetcher.
        self.session = session
        self.provider = provider

    def refresh_card(self, card_id: str) -> int:
        """Fetch and persist new snapshots. Returns the number of rows written."""
        if self.provider is None:
            raise RuntimeError(
                "PriceService was constructed without a provider; refresh_card is unavailable"
            )
        written = 0
        for quote in self.provider.fetch(card_id):
            stamp = quote.source_updated_at or ""
            if self._already_recorded(quote.card_id, quote.source, quote.variant, stamp):
                continue
            # The backup source can be months behind. An older price saved now would
            # become "the latest", so it is left out.
            newest = self._newest(quote.card_id, quote.source, quote.variant)
            if newest is not None and stamp < newest.source_updated_at:
                continue
            self.session.add(
                PriceSnapshot(
                    card_id=quote.card_id,
                    source=quote.source,
                    variant=quote.variant,
                    low=quote.low,
                    mid=quote.mid,
                    high=quote.high,
                    market=quote.market,
                    source_updated_at=stamp,
                    via=quote.via,
                )
            )
            written += 1
        self.session.commit()
        return written

    def latest_price(self, card_id: str, variant: str) -> PriceSnapshot | None:
        """Newest TCGplayer snapshot for this printing, in US dollars, or None.

        Cardmarket is deliberately not a fallback: its prices are in euros and cover
        every printing at once, and every caller adds this figure up as dollars. Those
        rows stay in the table and `GET /cards/{id}/prices` shows them beside this one.
        """
        printing = self.printing(card_id, variant)
        looked_up = self._newest(card_id, "tcgplayer", printing)
        listed = self.session.get(CatalogPrice, (card_id, printing))
        if listed is None or listed.market is None:
            return looked_up
        if looked_up is not None and looked_up.source_updated_at >= listed.source_updated_at:
            return looked_up
        return _as_snapshot(listed)

    def listed(self, card_id: str) -> list[PriceSnapshot]:
        """What the daily lists say for each printing of this card."""
        rows = self.session.scalars(select(CatalogPrice).where(CatalogPrice.card_id == card_id))
        return [_as_snapshot(row) for row in rows if row.market is not None]

    def other_version(self, card_id: str) -> float | None:
        """What the dearest other version with this card's number sells for, if there is one."""
        return self.session.scalars(
            select(CatalogPrice.other_market).where(CatalogPrice.card_id == card_id).limit(1)
        ).first()

    def printings(self, card_id: str) -> set[str]:
        """Every printing TCGplayer lists for this card. Empty when it has none on file."""
        return set(
            self.session.scalars(
                select(PriceSnapshot.variant)
                .where(PriceSnapshot.card_id == card_id, PriceSnapshot.source == "tcgplayer")
                .distinct()
            ).all()
        ) | set(
            self.session.scalars(
                select(CatalogPrice.variant).where(CatalogPrice.card_id == card_id)
            ).all()
        )

    def printing(self, card_id: str, variant: str) -> str:
        """The TCGplayer printing that `variant` means for this card.

        "normal" is what a card is saved as when nobody picks a printing, but many cards
        were only ever printed as a holo. When TCGplayer has no "normal" and exactly one
        printing that is not a reverse holo, it can only be that one. With two or more
        (first edition and unlimited, say) nothing is assumed and the card stays unpriced.
        """
        if variant != "normal":
            return variant
        listed = self.printings(card_id)
        standard = [v for v in listed if "reverse" not in v.lower()]
        return standard[0] if "normal" not in listed and len(standard) == 1 else variant

    def price_history(
        self,
        card_id: str,
        variant: str,
        since: datetime | None = None,
        days: int | None = None,
    ) -> list[PriceSnapshot]:
        """One point per source_updated_at, oldest first, in US dollars.

        Uses the same source and printing as latest_price, so the chart and the headline
        price agree on what 'the price' is. Ordered by fetched_at (the indexed
        observation time); source_updated_at is a free-text stamp.
        """
        if since is None and days is not None:
            since = datetime.now(timezone.utc) - timedelta(days=days)

        stmt = select(PriceSnapshot).where(
            PriceSnapshot.card_id == card_id,
            PriceSnapshot.source == "tcgplayer",
            PriceSnapshot.variant == self.printing(card_id, variant),
        )
        if since is not None:
            stmt = stmt.where(PriceSnapshot.fetched_at >= since)
        stmt = stmt.order_by(PriceSnapshot.fetched_at.asc(), PriceSnapshot.id.asc())

        rows = self.session.scalars(stmt).all()

        by_date: dict[str, PriceSnapshot] = {}
        for row in rows:
            by_date.setdefault(row.source_updated_at, row)
        return list(by_date.values())

    def _newest(self, card_id: str, source: str, variant: str) -> PriceSnapshot | None:
        return self.session.scalars(
            select(PriceSnapshot)
            .where(
                PriceSnapshot.card_id == card_id,
                PriceSnapshot.source == source,
                PriceSnapshot.variant == variant,
            )
            # id breaks fetched_at ties: _utcnow() is evaluated per row in a single
            # flush, and Windows clock granularity (~15ms) produces real ties.
            .order_by(PriceSnapshot.fetched_at.desc(), PriceSnapshot.id.desc())
            .limit(1)
        ).first()

    def _already_recorded(
        self, card_id: str, source: str, variant: str, source_updated_at: str
    ) -> bool:
        existing = self.session.scalars(
            select(PriceSnapshot).where(
                PriceSnapshot.card_id == card_id,
                PriceSnapshot.source == source,
                PriceSnapshot.variant == variant,
                PriceSnapshot.source_updated_at == source_updated_at,
            )
        ).first()
        return existing is not None


def _as_snapshot(row: CatalogPrice) -> PriceSnapshot:
    """The same shape every reader already uses. Never added to a session."""
    return PriceSnapshot(
        card_id=row.card_id,
        source="tcgplayer",
        variant=row.variant,
        low=row.low,
        mid=row.mid,
        high=row.high,
        market=row.market,
        source_updated_at=row.source_updated_at,
        fetched_at=row.fetched_at,
        via="tcgcsv",
    )
