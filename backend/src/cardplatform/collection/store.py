"""Owns collection rows and values them against the latest recorded prices."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from cardplatform.db.models import Card, CollectionItem, PriceSnapshot
from cardplatform.prices.service import PriceService


@dataclass(frozen=True)
class Worth:
    """What one copy counts as: the owner's own value when set, else the market price.
    `source` is "own" for the former, so the two are never mistaken for each other."""

    market: float
    low: float | None
    high: float | None
    source: str
    source_updated_at: str


@dataclass(frozen=True)
class Valuation:
    market_value: float
    cost_basis: float
    unrealized: float
    unpriced_items: int


@dataclass(frozen=True)
class PortfolioItem:
    """One holding enriched with its resolved market price and unrealized P/L.

    market_price/unrealized are None when the item is unpriced; unrealized is also None
    when there is no cost basis, because a price with no purchase cost is not a gain.
    """

    id: int
    card_id: str
    card_name: str
    set_id: str
    set_name: str
    variant: str
    quantity: int
    acquired_price: float | None
    acquired_at: datetime | None
    condition: str | None
    notes: str | None
    market_price: float | None
    market_source: str | None
    market_source_updated_at: str | None
    unrealized: float | None
    priced: bool
    # Catalog art, so the Vault can show the card itself. None when the catalog has none.
    image_small: str | None = None
    # What `variant` means for this card: "normal" on a holo-only card is the holo.
    printing: str | None = None
    # The card exists in more than one printing and nobody has said which this is.
    printing_unsure: bool = False
    own_value: float | None = None
    location: str | None = None


@dataclass(frozen=True)
class Placed:
    """What came of saving where one card is. `unsure` means the copies differ and
    nothing says which one it is; nothing was changed for `unsure` and `not_owned`."""

    card_id: str
    status: Literal["saved", "not_owned", "unsure"]
    moved_from: str | None = None


@dataclass(frozen=True)
class Allocation:
    set_id: str
    set_name: str
    market_value: float
    cost_basis: float
    item_count: int


@dataclass(frozen=True)
class PortfolioSummary:
    market_value: float
    cost_basis: float
    unrealized: float
    unpriced_items: int
    priced_items: int
    allocation: list[Allocation]
    top_gainers: list[PortfolioItem]
    top_losers: list[PortfolioItem]


@dataclass(frozen=True)
class Portfolio:
    summary: PortfolioSummary
    items: list[PortfolioItem]


@dataclass(frozen=True)
class InsuranceLine:
    """One holding's replacement-value provenance for a printable insurance schedule.

    low/market/high are the raw figures from the same proven snapshot the rest of the
    app uses (None when the snapshot omits them, or when the holding is unpriced).
    `priced` is False when there is no usable market figure — such a line still appears
    in the schedule (so nothing is silently dropped) but contributes to no band total.
    """

    card_id: str
    card_name: str
    set_name: str
    variant: str
    quantity: int
    low: float | None
    market: float | None
    high: float | None
    source: str | None
    source_updated_at: str | None
    priced: bool


@dataclass(frozen=True)
class InsuranceValue:
    """Replacement-value bands for the collection, from proven price snapshots.

    conservative = low (fallback to market when low is missing); median = market;
    aggressive = high (fallback to market when high is missing). Unpriced cards are
    excluded from all three totals and counted in unpriced_items — never guessed at
    $0. The schedule lists every holding (priced and unpriced) with per-line source
    and source_updated_at so a printed schedule never shows a number without saying
    where it came from.
    """

    conservative: float
    median: float
    aggressive: float
    priced_items: int
    unpriced_items: int
    schedule: list[InsuranceLine]
    caveat: str


@dataclass(frozen=True)
class HoldingShare:
    """One holding's slice of the collection's *priced* value.

    market_value = market x quantity. share = market_value / priced_total (0.0
    when there is no priced value to divide). cumulative_share is the running
    total of share down the ranked list — the input to the concentration ratios.
    """

    card_id: str
    card_name: str
    set_name: str
    variant: str
    quantity: int
    market_value: float
    share: float
    cumulative_share: float


@dataclass(frozen=True)
class BucketShare:
    """One grouping (by rarity / supertype / set) of the collection's value.

    market_value is the sum of priced holdings in the bucket (0.0 when the
    bucket's holdings are all unpriced). share = market_value / priced_total.
    holdings counts CollectionItem rows; quantity sums their quantities. A
    bucket with holdings but no priced value still appears — share 0.0, never
    silently dropped and never estimated at $0.
    """

    label: str
    market_value: float
    share: float
    holdings: int
    quantity: int


@dataclass(frozen=True)
class Concentration:
    """How few holdings carry most of the priced value. Every field is None when
    there is no priced value (a collection with 0 priced holdings has nothing to
    concentrate); priced_holdings is always a real count. cards_for_XX is the
    smallest number of top holdings whose cumulative share reaches XX% — since
    the full priced collection sums to 100%, every threshold is reachable once
    priced_total > 0, so the None fields signal 'no priced value', not an
    unreachable threshold."""

    top_share: float | None
    cards_for_50: int | None
    cards_for_80: int | None
    cards_for_90: int | None
    priced_holdings: int


@dataclass(frozen=True)
class Diversification:
    """Concentration + diversification of the collection's *priced* value.

    priced_total is the sum of market x quantity across priced holdings only;
    unpriced cards are counted in unpriced_items and excluded from every total
    and every share, never estimated at $0. top_holdings are the (up to) 10
    largest priced holdings. by_rarity / by_supertype / by_set group every
    holding (priced and unpriced) so an all-unpriced bucket still shows up at
    share 0.0.
    """

    priced_total: float
    priced_items: int
    unpriced_items: int
    total_items: int
    top_holdings: list[HoldingShare]
    concentration: Concentration
    by_rarity: list[BucketShare]
    by_supertype: list[BucketShare]
    by_set: list[BucketShare]
    caveat: str


@dataclass(frozen=True)
class PortfolioValuePoint:
    """One point on the portfolio value-over-time reconstruction.

    market_value is the sum of market x quantity across holdings priced at or before
    `observed_at`, using the same tcgplayer-then-cardmarket resolution latest_price
    uses, evaluated at that point in time. Unpriced holdings are excluded (counted
    only in unpriced_items), never guessed at $0. observed_at is the snapshot
    fetched_at — the indexed observation time the per-card chart also keys on.
    """

    observed_at: datetime
    market_value: float
    priced_items: int
    unpriced_items: int


@dataclass(frozen=True)
class PortfolioHistory:
    """Reconstructed portfolio market value over time.

    points is the per-observation total, oldest first. The reconstruction holds the
    CURRENT set of holdings and quantities fixed and asks, at each past price
    observation, 'what would these cards have been worth then?' — so a card you've
    since sold or added is not reflected in past totals. priced_items /
    unpriced_items are the current counts the reconstruction is based on. Empty
    points means there is no price history yet (a young collection or one that has
    never been refreshed), not a $0 valuation.
    """

    points: list[PortfolioValuePoint]
    priced_items: int
    unpriced_items: int
    total_items: int
    caveat: str


@dataclass(frozen=True)
class FreshnessBand:
    """One age band of the collection's priced holdings.

    label is 'fresh' / 'aging' / 'stale' / 'outdated'. max_age_days is the band's
    exclusive upper bound in days (None for 'outdated', which has no upper bound).
    holdings / quantity count the priced holdings in the band; market_value is the
    sum of market x quantity across them; share is market_value / priced_value_total
    (0.0 when there is no priced value). A band with no holdings still appears —
    holdings 0, market_value 0.0 — so the four bands are always a complete picture.
    """

    label: str
    max_age_days: int | None
    holdings: int
    quantity: int
    market_value: float
    share: float


@dataclass(frozen=True)
class PriceFreshness:
    """How stale the collection's pricing is, banded by the age of each holding's
    latest price snapshot.

    Staleness is measured by ``fetched_at`` — when the app last refreshed the price
    the holding is valued at — NOT by the provider's own data stamp (which is
    free-text and provider-specific). An old fetched_at means 'we haven't checked
    recently', so a refresh will update it. bands is always the four labels in order
    (fresh / aging / stale / outdated). unpriced_holdings are counted separately and
    excluded from every band, never guessed at $0. oldest / newest_fetched_at bound
    the priced holdings' refresh times (None when nothing is priced).
    """

    bands: list[FreshnessBand]
    priced_holdings: int
    unpriced_holdings: int
    total_holdings: int
    priced_value_total: float
    oldest_fetched_at: datetime | None
    newest_fetched_at: datetime | None
    caveat: str


@dataclass(frozen=True)
class AcquisitionPoint:
    """One point on the collection-growth timeline.

    observed_at is a holding's acquired_at (when it was added to the vault).
    cumulative_cards is the total card quantity across holdings acquired at or
    before observed_at. cumulative_cost_basis is the sum of acquired_price x
    quantity across holdings acquired at/before observed_at that have a recorded
    purchase price — holdings without a purchase price raise the card count only,
    never a fabricated $0 cost line.
    """

    observed_at: datetime
    cumulative_cards: int
    cumulative_cost_basis: float


@dataclass(frozen=True)
class AcquisitionTimeline:
    """The collection's growth over time, reconstructed from each holding's
    acquired_at (the moment it was added to the vault).

    Distinct from PortfolioHistory (price-driven value-over-time): this is
    acquisition-driven — when you *built* the collection, not what it was worth.
    points is one per distinct acquired_at, oldest-first. holdings_without_cost is
    the count of holdings with no recorded purchase price; they raise the card
    line but never the cost line (never $0). undated_holdings (acquired_at null)
    are excluded from the timeline and counted separately — never a fabricated
    point at "time zero". An empty collection has no points, not a point at 0.
    """

    points: list[AcquisitionPoint]
    total_holdings: int
    holdings_with_cost: int
    holdings_without_cost: int
    undated_holdings: int
    total_cards: int
    total_cost_basis: float
    caveat: str


_INSURANCE_CAVEAT = (
    "What it could cost to replace your cards, from the same TCGplayer prices as the rest "
    "of the app. Cards with no price are left out. An estimate, not an appraisal."
)


_DIVERSIFICATION_CAVEAT = (
    "Concentration of the collection's *priced* value. Shares are computed against "
    "the sum of priced holdings only; unpriced cards are counted in unpriced_items "
    "and excluded from every total and every share, never estimated at $0. A high "
    "concentration (a few cards carrying most of the value) is a risk flag, not a "
    "verdict — diversification is descriptive, never a recommendation to trade."
)


_PORTFOLIO_HISTORY_CAVEAT = (
    "Reconstructed from append-only price snapshots: at each observation, your "
    "current holdings are valued at the most recent price recorded at or before "
    "that time, using the same TCGplayer-then-Cardmarket resolution the rest of the "
    "app uses. Cards you've since sold or added aren't reflected in past totals, "
    "and unpriced holdings are excluded (never $0). Values you set yourself aren't used here. Depth depends on your "
    "price-refresh cadence — a short line is a young history, not censored data."
)


_FRESHNESS_CAVEAT = (
    "Price freshness is measured by when the app last refreshed each holding's "
    "price (fetched_at), not by the provider's own data stamp. An old band means "
    "'we haven't checked recently' — a refresh updates it. Unpriced holdings are "
    "counted separately and excluded from every band, never guessed at $0. This is "
    "descriptive — a stale collection is a prompt to refresh, never a verdict on value."
)


_ACQUISITION_CAVEAT = (
    "Collection growth reconstructed from each holding's acquired_at — the moment it "
    "was added to the vault, not its print date. The card line counts every holding; "
    "the cost line sums only holdings with a recorded purchase price, so unpriced "
    "acquisitions raise the card line but never a fabricated $0 cost line. Holdings "
    "with no acquired_at are excluded from the timeline and counted separately, never "
    "a point at time zero. Cards you've since removed aren't reflected — this is your "
    "current vault, grown forward."
)


# (label, exclusive upper bound in days). 'outdated' has no upper bound (None).
# Ordered fresh -> aging -> stale -> outdated so the UI renders a complete picture.
_FRESHNESS_BANDS: list[tuple[str, int | None]] = [
    ("fresh", 7),
    ("aging", 30),
    ("stale", 90),
    ("outdated", None),
]


def _join_notes(item: CollectionItem, notes: str | None) -> None:
    if notes and notes != item.notes:
        item.notes = f"{item.notes}; {notes}" if item.notes else notes


class CollectionStore:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.prices = PriceService(session)

    def add(
        self,
        card_id: str,
        variant: str = "normal",
        quantity: int = 1,
        acquired_price: float | None = None,
        condition: str | None = None,
        notes: str | None = None,
        acquired_at: datetime | None = None,
        own_value: float | None = None,
        location: str | None = None,
    ) -> CollectionItem:
        """Add copies of a card. They join a row of the same printing only when price paid,
        condition and place agree and it has no value of its own; otherwise they get a row,
        so a second copy never takes on the first one's cost, grade, value or place."""
        if self.session.get(Card, card_id) is None:
            raise ValueError(f"unknown card: {card_id!r}")

        now = datetime.now(timezone.utc)
        item = self._twin(card_id, variant, acquired_price, condition, own_value, location)
        if item is None:
            item = CollectionItem(
                card_id=card_id,
                variant=variant,
                quantity=quantity,
                acquired_price=acquired_price,
                condition=condition,
                notes=notes,
                acquired_at=acquired_at or now,
                own_value=own_value,
                own_value_at=now if own_value is not None else None,
                location=location,
            )
            self.session.add(item)
        else:
            item.quantity += quantity
            _join_notes(item, notes)
            if variant == "normal":
                item.printing_checked_at = None  # nobody has looked at the new copies
        self.session.commit()
        return item

    def remove(self, card_id: str, variant: str = "normal", quantity: int = 1) -> None:
        """Remove copies. Removing more than held, or a card never held, is a no-op
        rather than an error — callers should not have to check first."""
        item = self._find(card_id, variant)
        if item is None:
            return

        item.quantity -= quantity
        if item.quantity <= 0:
            self.session.delete(item)
        self.session.commit()

    def remove_item(self, item_id: int, quantity: int | None = None) -> None:
        """Remove copies from one row, all of them by default. LookupError if unknown."""
        item = self._get(item_id)
        if quantity is None or quantity >= item.quantity:
            self.session.delete(item)
        else:
            item.quantity -= quantity
        self.session.commit()

    def update(self, item_id: int, changes: dict, copies: int | None = None) -> CollectionItem:
        """Set the given fields on a row, or on `copies` of it, which then get their own
        row. Fields not in `changes` are left alone. Returns the changed row."""
        item = self._get(item_id)
        if copies is not None and not 1 <= copies <= item.quantity:
            raise ValueError(f"You have {item.quantity} of these.")
        if copies is not None and copies < item.quantity:
            item.quantity -= copies
            item = self._clone(item, item.variant, copies)
        for name, value in changes.items():
            setattr(item, name, value)
        if "own_value" in changes:
            item.own_value_at = (
                datetime.now(timezone.utc) if item.own_value is not None else None
            )
        self.session.commit()
        return item

    def locate(self, card_ids: list[str], location: str) -> list[Placed]:
        """Save that these cards, all of them together, are at `location`. Never adds a
        copy. Send every card seen there: a card listed twice means two copies, and ones
        already saved there count, so scanning a page again changes nothing."""
        needed = Counter(card_ids)
        placed: dict[str, list[Placed]] = {}
        for card_id, wanted in needed.items():
            rows = list(
                self.session.scalars(
                    select(CollectionItem)
                    .where(CollectionItem.card_id == card_id)
                    .order_by(CollectionItem.id)
                )
            )
            here = sum(r.quantity for r in rows if r.location == location)
            results = [Placed(card_id, "saved")] * min(here, wanted)
            # Copies with no place yet come first; only then is one moved.
            for pool in (
                [r for r in rows if r.location is None],
                [r for r in rows if r.location not in (None, location)],
            ):
                short = wanted - len(results)
                owned = sum(r.quantity for r in pool)
                if short == 0 or owned == 0:
                    continue
                kinds = {(r.variant, r.condition, r.own_value, r.location) for r in pool}
                if owned > short and len(kinds) > 1:
                    results += [Placed(card_id, "unsure")] * short
                    break
                for row in pool:
                    take = min(row.quantity, wanted - len(results))
                    if take > 0:
                        results += [Placed(card_id, "saved", row.location)] * take
                        self._move(row, take, location)
            placed[card_id] = results + [Placed(card_id, "not_owned")] * (wanted - len(results))
        self.session.commit()
        return [placed[card_id].pop(0) for card_id in card_ids]

    def _move(self, item: CollectionItem, copies: int, location: str) -> None:
        target = self._twin(
            item.card_id, item.variant, item.acquired_price, item.condition, item.own_value, location
        )
        if target is not None:
            target.quantity += copies
            _join_notes(target, item.notes)
            if item.printing_checked_at is None:
                target.printing_checked_at = None
        elif copies == item.quantity:
            item.location = location
            return
        else:
            self._clone(item, item.variant, copies).location = location
        item.quantity -= copies
        if item.quantity == 0:
            self.session.delete(item)
        self.session.flush()

    def list_items(self) -> list[CollectionItem]:
        return list(
            self.session.scalars(select(CollectionItem).order_by(CollectionItem.id)).all()
        )

    def total_value(self) -> Valuation:
        """Value the collection conservatively: an item we cannot price contributes
        nothing to market value and is counted, never estimated from a neighbour."""
        market_value = 0.0
        cost_basis = 0.0
        unrealized = 0.0
        unpriced_items = 0

        for item in self.list_items():
            if item.acquired_price is not None:
                cost_basis += item.acquired_price * item.quantity

            snapshot = self._worth(item)
            if snapshot is None or snapshot.market is None:
                unpriced_items += 1
                continue
            market_value += snapshot.market * item.quantity
            if item.acquired_price is not None:
                unrealized += (snapshot.market - item.acquired_price) * item.quantity

        return Valuation(
            market_value=market_value,
            cost_basis=cost_basis,
            unrealized=unrealized,
            unpriced_items=unpriced_items,
        )

    def insurance_value(self) -> InsuranceValue:
        """Replacement-value bands for insurance: conservative (low), median (market),
        aggressive (high), each summed across priced holdings × quantity.

        Uses the same `latest_price` resolution as total_value (TCGplayer snapshot
        preferred, Cardmarket aggregate fallback). low/high fall back to market when
        the snapshot omits them, so a holding with only a market figure still
        contributes to all three bands at its best-known value. Unpriced holdings
        (no snapshot or market is None) are excluded from every total and counted in
        unpriced_items — never estimated at $0. The schedule lists every holding with
        per-line source + source_updated_at (the "" sentinel coerced to None).
        """
        conservative = 0.0
        median = 0.0
        aggressive = 0.0
        priced_items = 0
        unpriced_items = 0
        schedule: list[InsuranceLine] = []

        for item in self.list_items():
            snapshot = self._worth(item)
            market = snapshot.market if snapshot is not None else None
            low = snapshot.low if snapshot is not None else None
            high = snapshot.high if snapshot is not None else None
            priced = market is not None

            if priced:
                conservative += (low if low is not None else market) * item.quantity
                median += market * item.quantity
                aggressive += (high if high is not None else market) * item.quantity
                priced_items += 1
                source = snapshot.source
                source_updated_at = snapshot.source_updated_at or None
            else:
                unpriced_items += 1
                source = None
                source_updated_at = None

            schedule.append(
                InsuranceLine(
                    card_id=item.card_id,
                    card_name=item.card.name,
                    set_name=item.card.card_set.name,
                    variant=item.variant,
                    quantity=item.quantity,
                    low=low,
                    market=market,
                    high=high,
                    source=source,
                    source_updated_at=source_updated_at,
                    priced=priced,
                )
            )

        return InsuranceValue(
            conservative=conservative,
            median=median,
            aggressive=aggressive,
            priced_items=priced_items,
            unpriced_items=unpriced_items,
            schedule=schedule,
            caveat=_INSURANCE_CAVEAT,
        )

    def diversification(self) -> Diversification:
        """Concentration + diversification of the collection's *priced* value.

        One pass over every holding resolves its priced market value via the same
        `latest_price` the rest of the app uses. priced_total is the sum of
        market x quantity across priced holdings; unpriced holdings are counted in
        unpriced_items and excluded from every total and every share, never
        estimated at $0. top_holdings ranks the (up to) 10 largest priced holdings
        with share + cumulative_share. concentration gives the smallest number of
        top holdings reaching 50/80/90% of priced value (None when priced_total is
        0 or the threshold is unreachable). by_rarity / by_supertype / by_set group
        every holding — an all-unpriced bucket still appears at share 0.0.
        """
        rows = self.list_items()
        priced_total = 0.0
        unpriced_items = 0
        recs: list[tuple[CollectionItem, float | None]] = []
        for row in rows:
            snapshot = self._worth(row)
            market = snapshot.market if snapshot is not None else None
            if market is None:
                unpriced_items += 1
                recs.append((row, None))
            else:
                value = market * row.quantity
                priced_total += value
                recs.append((row, value))

        priced_recs = sorted(
            ((row, mv) for row, mv in recs if mv is not None),
            key=lambda rm: rm[1],
            reverse=True,
        )

        top_holdings: list[HoldingShare] = []
        cumulative = 0.0
        for row, value in priced_recs[:10]:
            share = value / priced_total if priced_total else 0.0
            cumulative += share
            top_holdings.append(
                HoldingShare(
                    card_id=row.card_id,
                    card_name=row.card.name,
                    set_name=row.card.card_set.name,
                    variant=row.variant,
                    quantity=row.quantity,
                    market_value=value,
                    share=share,
                    cumulative_share=cumulative,
                )
            )

        if priced_total > 0 and priced_recs:
            running = 0.0
            cards_for_50 = cards_for_80 = cards_for_90 = None
            # Epsilon absorbs floating-point drift so the count matches the
            # rounded cumulative share the UI shows (e.g. 0.7 + 0.2 accumulates
            # to 0.8999…, which must still count as reaching the 90% threshold).
            eps = 1e-9
            for index, (_, value) in enumerate(priced_recs, start=1):
                running += value / priced_total
                if cards_for_50 is None and running >= 0.5 - eps:
                    cards_for_50 = index
                if cards_for_80 is None and running >= 0.8 - eps:
                    cards_for_80 = index
                if cards_for_90 is None and running >= 0.9 - eps:
                    cards_for_90 = index
            top_share = priced_recs[0][1] / priced_total
            concentration = Concentration(
                top_share=top_share,
                cards_for_50=cards_for_50,
                cards_for_80=cards_for_80,
                cards_for_90=cards_for_90,
                priced_holdings=len(priced_recs),
            )
        else:
            concentration = Concentration(
                top_share=None,
                cards_for_50=None,
                cards_for_80=None,
                cards_for_90=None,
                priced_holdings=len(priced_recs),
            )

        by_rarity = self._diversification_buckets(
            recs, priced_total, key=lambda r: r.card.rarity or "Unknown"
        )
        by_supertype = self._diversification_buckets(
            recs, priced_total, key=lambda r: r.card.supertype or "Unknown"
        )
        by_set = self._diversification_buckets(
            recs, priced_total, key=lambda r: r.card.card_set.name
        )

        return Diversification(
            priced_total=priced_total,
            priced_items=len(priced_recs),
            unpriced_items=unpriced_items,
            total_items=len(rows),
            top_holdings=top_holdings,
            concentration=concentration,
            by_rarity=by_rarity,
            by_supertype=by_supertype,
            by_set=by_set,
            caveat=_DIVERSIFICATION_CAVEAT,
        )

    @staticmethod
    def _diversification_buckets(
        recs: list[tuple[CollectionItem, float | None]],
        priced_total: float,
        *,
        key,
    ) -> list[BucketShare]:
        """Group holdings by ``key(row)`` (rarity / supertype / set name). Each
        bucket accumulates market_value from its priced holdings only (0.0 when
        all its holdings are unpriced), counts holdings and sums quantities. A
        bucket with holdings but no priced value still appears — share 0.0,
        never dropped and never estimated at $0. Sorted by market value desc."""
        buckets: dict[str, dict[str, float]] = {}
        for row, value in recs:
            label = key(row)
            bucket = buckets.setdefault(
                label, {"market_value": 0.0, "holdings": 0, "quantity": 0}
            )
            bucket["holdings"] += 1
            bucket["quantity"] += row.quantity
            if value is not None:
                bucket["market_value"] += value

        shares = [
            BucketShare(
                label=label,
                market_value=b["market_value"],
                share=b["market_value"] / priced_total if priced_total else 0.0,
                holdings=int(b["holdings"]),
                quantity=int(b["quantity"]),
            )
            for label, b in buckets.items()
        ]
        shares.sort(key=lambda s: s.market_value, reverse=True)
        return shares

    def portfolio(self) -> Portfolio:
        """The collection as priced holdings plus a summary: per-item market value and
        unrealized P/L, allocation by set, and top movers. All pricing stays server-side
        — the frontend never resolves 'the latest price' itself."""
        items = [self._portfolio_item(row) for row in self.list_items()]
        return Portfolio(summary=self._summary(items), items=items)

    def summary(self) -> PortfolioSummary:
        """Summary without the full holdings list (a lightweight portfolio read)."""
        items = [self._portfolio_item(row) for row in self.list_items()]
        return self._summary(items)

    def portfolio_history(
        self,
        since: datetime | None = None,
        days: int | None = None,
    ) -> PortfolioHistory:
        """Reconstruct the portfolio's total market value at each past price
        observation, for the *current* set of holdings.

        For each holding we build an effective-price step timeline using the same
        tcgplayer-then-cardmarket resolution ``latest_price`` uses, but evaluated
        point-in-time: at observation T the effective price is the newest TCGplayer
        snapshot (this variant) at or before T, else the newest Cardmarket aggregate
        at or before T — so the chart shows the same notion of 'the price' the rest
        of the app uses, never a blend of sources. We then walk every distinct
        observation time (the union of all holdings' snapshot fetched_at, oldest
        first) and sum market x quantity across holdings priced at or before that
        time. Unpriced holdings contribute nothing and are counted in unpriced_items,
        never $0.

        ``since`` / ``days`` only filter which observation times are EMITTED — the
        per-holding timelines still include earlier snapshots, so a holding priced
        before the window still contributes its correct pre-window price to points
        inside it. Empty points means there is no price history yet, not a $0
        valuation.
        """
        rows = self.list_items()
        total_items = len(rows)
        if total_items == 0:
            return PortfolioHistory(
                points=[],
                priced_items=0,
                unpriced_items=0,
                total_items=0,
                caveat=_PORTFOLIO_HISTORY_CAVEAT,
            )

        if since is None and days is not None:
            since = datetime.now(timezone.utc) - timedelta(days=days)

        # Per holding: parallel (times, effs) step-function lists. times are the
        # fetched_at at which the holding's effective price was last updated, sorted
        # ascending; effs[i] is the effective market price observed at times[i]
        # (None before the holding's first observation). The union of all times is
        # the chart's x axis.
        holding_timelines: list[tuple[list[datetime], list[float | None], int]] = []
        global_times: list[datetime] = []
        for row in rows:
            times, effs = self._effective_price_timeline(row.card_id, row.variant)
            holding_timelines.append((times, effs, row.quantity))
            global_times.extend(times)

        if not global_times:
            # Holdings exist but none has any price snapshot yet.
            return PortfolioHistory(
                points=[],
                priced_items=0,
                unpriced_items=total_items,
                total_items=total_items,
                caveat=_PORTFOLIO_HISTORY_CAVEAT,
            )

        global_times.sort()
        points: list[PortfolioValuePoint] = []
        seen: set[datetime] = set()
        for t in global_times:
            # Dedupe: a holding may have two snapshots sharing a fetched_at; the
            # union still emits one portfolio point per distinct observation time.
            if t in seen:
                continue
            if since is not None and t < since:
                continue
            seen.add(t)
            market_value = 0.0
            priced_items = 0
            for times, effs, qty in holding_timelines:
                idx = bisect_right(times, t) - 1
                if idx < 0:
                    # This holding has no observation at or before t yet — unpriced.
                    continue
                eff = effs[idx]
                if eff is None:
                    continue
                market_value += eff * qty
                priced_items += 1
            points.append(
                PortfolioValuePoint(
                    observed_at=t,
                    market_value=market_value,
                    priced_items=priced_items,
                    unpriced_items=total_items - priced_items,
                )
            )

        return PortfolioHistory(
            points=points,
            priced_items=points[-1].priced_items if points else 0,
            unpriced_items=points[-1].unpriced_items if points else total_items,
            total_items=total_items,
            caveat=_PORTFOLIO_HISTORY_CAVEAT,
        )

    def _effective_price_timeline(
        self, card_id: str, variant: str
    ) -> tuple[list[datetime], list[float | None]]:
        """Every price this holding has had, oldest first, as (times, prices).

        Uses the same source and printing as ``PriceService.latest_price``, so sampling
        at an observation time with ``bisect_right`` gives its price as of that moment.
        """
        rows = self.session.scalars(
            select(PriceSnapshot)
            .where(
                PriceSnapshot.card_id == card_id,
                PriceSnapshot.source == "tcgplayer",
                PriceSnapshot.variant == self.prices.printing(card_id, variant),
            )
            .order_by(PriceSnapshot.fetched_at.asc(), PriceSnapshot.id.asc())
        ).all()
        times = [row.fetched_at for row in rows]
        effs = [row.market for row in rows]
        return times, effs

    def price_freshness(self, now: datetime | None = None) -> PriceFreshness:
        """Band the collection's priced holdings by the age of their latest price
        snapshot's ``fetched_at`` — i.e. how long since the app last refreshed each
        holding's price. Staleness is by our refresh time, not the provider's data
        stamp; an old band is a prompt to refresh, never a verdict on value.

        Each priced holding lands in exactly one of fresh (<7d) / aging (7-30d) /
        stale (30-90d) / outdated (>90d). Bands carry count, quantity, market_value,
        and share of priced_value_total; a band with no holdings still appears at
        zero so the four bands are always a complete picture. Unpriced holdings (no
        snapshot, or a snapshot with no market figure) are counted separately and
        excluded from every band, never $0. ``now`` defaults to the current time but
        can be pinned for deterministic tests.
        """
        now = now or datetime.now(timezone.utc)
        rows = self.list_items()
        total = len(rows)
        accum: dict[str, dict[str, float]] = {
            label: {"holdings": 0, "quantity": 0, "market_value": 0.0}
            for label, _ in _FRESHNESS_BANDS
        }
        priced_value_total = 0.0
        unpriced = 0
        fetched_ats: list[datetime] = []

        for row in rows:
            snapshot = self.prices.latest_price(row.card_id, row.variant)
            if snapshot is None or snapshot.market is None:
                unpriced += 1
                continue
            value = snapshot.market * row.quantity
            priced_value_total += value
            fetched_ats.append(snapshot.fetched_at)
            age_days = (now - snapshot.fetched_at).total_seconds() / 86400.0
            label = self._freshness_label(age_days)
            accum[label]["holdings"] += 1
            accum[label]["quantity"] += row.quantity
            accum[label]["market_value"] += value

        bands = [
            FreshnessBand(
                label=label,
                max_age_days=max_age,
                holdings=int(accum[label]["holdings"]),
                quantity=int(accum[label]["quantity"]),
                market_value=accum[label]["market_value"],
                share=(accum[label]["market_value"] / priced_value_total)
                if priced_value_total
                else 0.0,
            )
            for label, max_age in _FRESHNESS_BANDS
        ]

        return PriceFreshness(
            bands=bands,
            priced_holdings=total - unpriced,
            unpriced_holdings=unpriced,
            total_holdings=total,
            priced_value_total=priced_value_total,
            oldest_fetched_at=min(fetched_ats) if fetched_ats else None,
            newest_fetched_at=max(fetched_ats) if fetched_ats else None,
            caveat=_FRESHNESS_CAVEAT,
        )

    @staticmethod
    def _freshness_label(age_days: float) -> str:
        """Map an age in days to a band label. A negative age (clock skew, a
        snapshot fetched 'in the future') is treated as fresh."""
        for label, max_age in _FRESHNESS_BANDS:
            if max_age is None or age_days < max_age:
                return label
        return _FRESHNESS_BANDS[-1][0]

    def acquisition_timeline(self) -> AcquisitionTimeline:
        """The collection's growth over time — cumulative card count + cumulative
        cost basis at each distinct acquired_at, oldest-first.

        Each holding contributes its ``quantity`` to the card line at its
        ``acquired_at``; its ``acquired_price * quantity`` contributes to the cost
        line ONLY when a purchase price was recorded (unpriced acquisitions raise the
        card line but never a fabricated $0 cost line). Holdings with no
        ``acquired_at`` (None) are excluded from the timeline and counted in
        ``undated_holdings`` — never a fabricated point at time zero. An empty
        collection has no points, not a point at 0. Same-acquired_at holdings
        collapse to one point whose cumulative is the sum at that time.
        """
        rows = self.list_items()
        total_holdings = len(rows)
        undated = 0
        holdings_with_cost = 0
        holdings_without_cost = 0
        total_cards = 0
        total_cost_basis = 0.0

        # (acquired_at -> [quantity, cost_contribution]) accumulated per timestamp.
        per_time: dict[datetime, list[int]] = {}
        for row in rows:
            if row.acquired_at is None:
                undated += 1
                total_cards += row.quantity  # undated holdings still count toward the vault
                continue
            cost = 0.0
            if row.acquired_price is not None:
                cost = (row.acquired_price or 0.0) * row.quantity
                holdings_with_cost += 1
            else:
                holdings_without_cost += 1
            total_cards += row.quantity
            total_cost_basis += cost
            bucket = per_time.setdefault(row.acquired_at, [0, 0.0])
            bucket[0] += row.quantity
            bucket[1] += cost

        # Walk distinct acquired_at oldest-first, accumulating cumulatives.
        cum_cards = 0
        cum_cost = 0.0
        points: list[AcquisitionPoint] = []
        for acquired_at in sorted(per_time.keys()):
            qty, cost = per_time[acquired_at]
            cum_cards += qty
            cum_cost += cost
            points.append(
                AcquisitionPoint(
                    observed_at=acquired_at,
                    cumulative_cards=cum_cards,
                    cumulative_cost_basis=cum_cost,
                )
            )

        return AcquisitionTimeline(
            points=points,
            total_holdings=total_holdings,
            holdings_with_cost=holdings_with_cost,
            holdings_without_cost=holdings_without_cost,
            undated_holdings=undated,
            total_cards=total_cards,
            total_cost_basis=total_cost_basis,
            caveat=_ACQUISITION_CAVEAT,
        )

    def set_cost_basis(
        self,
        item_id: int,
        acquired_price: float | None,
        acquired_at: datetime | None = None,
        condition: str | None = None,
        notes: str | None = None,
    ) -> CollectionItem:
        """Backfill or correct the purchase details on an existing holding. acquired_price
        is set unconditionally (pass None to clear it); the other fields update only when
        provided, so a partial PATCH leaves them intact."""
        item = self.session.get(CollectionItem, item_id)
        if item is None:
            raise ValueError(f"unknown item: {item_id!r}")
        item.acquired_price = acquired_price
        if acquired_at is not None:
            item.acquired_at = acquired_at
        if condition is not None:
            item.condition = condition
        if notes is not None:
            item.notes = notes
        self.session.commit()
        return item

    def rest_checked(
        self,
        card_id: str,
        variant: str = "normal",
        acquired_price: float | None = None,
        condition: str | None = None,
        own_value: float | None = None,
        location: str | None = None,
    ) -> bool:
        """Whether the copies that new ones would join, if any, have a known printing.

        Asked before `add`, which clears that for the whole row."""
        twin = self._twin(card_id, variant, acquired_price, condition, own_value, location)
        return twin is None or twin.printing_checked_at is not None

    def change_printing(
        self,
        item_id: int,
        variant: str,
        quantity: int | None = None,
        rest_checked: bool = False,
    ) -> CollectionItem:
        """Say which printing some or all copies of a holding are. Returns the row that
        now holds them. LookupError for an unknown holding.

        Copies join an existing row of that printing only when price paid, condition, own
        value and place agree. A row holds one of each, so merging others would lose a figure.

        `rest_checked` says the copies left behind were settled earlier, so answering for
        the new ones does not bring the old question back.
        """
        item = self._get(item_id)
        moving = item.quantity if quantity is None else quantity
        if not 1 <= moving <= item.quantity:
            raise ValueError(f"You have {item.quantity} of these.")
        now = datetime.now(timezone.utc)
        if variant == item.variant:
            if moving == item.quantity or rest_checked:
                item.printing_checked_at = now
                self.session.commit()
            return item

        target = self._twin(
            item.card_id, variant, item.acquired_price, item.condition, item.own_value, item.location
        )
        if target is None and moving == item.quantity:
            item.variant = variant
            item.printing_checked_at = now
            self.session.commit()
            return item
        if target is None:
            target = self._clone(item, variant, moving)
            target.printing_checked_at = now
        else:
            target.quantity += moving
            _join_notes(target, item.notes)
        item.quantity -= moving
        if item.quantity == 0:
            self.session.delete(item)
        elif rest_checked:
            item.printing_checked_at = now
        self.session.commit()
        return target

    def _worth(self, row: CollectionItem) -> Worth | None:
        if row.own_value is not None:
            stamp = f"{row.own_value_at:%Y/%m/%d}" if row.own_value_at else ""
            return Worth(row.own_value, None, None, "own", stamp)
        snapshot = self.prices.latest_price(row.card_id, row.variant)
        if snapshot is None or snapshot.market is None:
            return None
        return Worth(
            snapshot.market, snapshot.low, snapshot.high, snapshot.source, snapshot.source_updated_at
        )

    def _portfolio_item(self, row: CollectionItem) -> PortfolioItem:
        snapshot = self._worth(row)
        market = snapshot.market if snapshot is not None else None
        priced = market is not None
        if market is not None and row.acquired_price is not None:
            unrealized = (market - row.acquired_price) * row.quantity
        else:
            unrealized = None
        return PortfolioItem(
            id=row.id,
            card_id=row.card_id,
            card_name=row.card.name,
            set_id=row.card.set_id,
            set_name=row.card.card_set.name,
            variant=row.variant,
            quantity=row.quantity,
            acquired_price=row.acquired_price,
            acquired_at=row.acquired_at,
            condition=row.condition,
            notes=row.notes,
            market_price=market,
            market_source=snapshot.source if priced else None,
            market_source_updated_at=snapshot.source_updated_at if priced else None,
            unrealized=unrealized,
            priced=priced,
            printing=self.prices.printing(row.card_id, row.variant),
            printing_unsure=(
                row.variant == "normal"
                and row.printing_checked_at is None
                and len(self.prices.printings(row.card_id)) > 1
            ),
            image_small=row.card.image_small,
            own_value=row.own_value,
            location=row.location,
        )

    def _summary(self, items: list[PortfolioItem]) -> PortfolioSummary:
        market_value = sum(
            i.market_price * i.quantity for i in items if i.market_price is not None
        )
        cost_basis = sum(
            i.acquired_price * i.quantity for i in items if i.acquired_price is not None
        )
        unpriced_items = sum(1 for i in items if not i.priced)
        priced_items = sum(1 for i in items if i.priced)

        allocation = self._allocation(items)
        movers = [i for i in items if i.unrealized is not None]
        ups = [i for i in movers if i.unrealized > 0]
        downs = [i for i in movers if i.unrealized < 0]
        top_gainers = sorted(ups, key=lambda i: i.unrealized, reverse=True)[:3]
        top_losers = sorted(downs, key=lambda i: i.unrealized)[:3]

        return PortfolioSummary(
            market_value=market_value,
            cost_basis=cost_basis,
            # Only cards with both a price and a cost. market_value - cost_basis would
            # count a card with no recorded cost as free, i.e. as pure profit, and an
            # unpriced one as a total loss.
            unrealized=sum(i.unrealized for i in movers),
            unpriced_items=unpriced_items,
            priced_items=priced_items,
            allocation=allocation,
            top_gainers=top_gainers,
            top_losers=top_losers,
        )

    @staticmethod
    def _allocation(items: list[PortfolioItem]) -> list[Allocation]:
        """Group holdings by set, summing market value and cost basis. Unpriced items
        contribute 0 to market value (never estimated) but still count toward item_count
        and cost basis, so allocation reflects real exposure."""
        by_set: dict[str, Allocation] = {}
        for i in items:
            mv = (i.market_price or 0.0) * i.quantity
            cb = (i.acquired_price or 0.0) * i.quantity
            existing = by_set.get(i.set_id)
            if existing is None:
                by_set[i.set_id] = Allocation(i.set_id, i.set_name, mv, cb, 1)
            else:
                by_set[i.set_id] = Allocation(
                    existing.set_id,
                    existing.set_name,
                    existing.market_value + mv,
                    existing.cost_basis + cb,
                    existing.item_count + 1,
                )
        return sorted(by_set.values(), key=lambda a: a.market_value, reverse=True)

    def _get(self, item_id: int) -> CollectionItem:
        item = self.session.get(CollectionItem, item_id)
        if item is None:
            raise LookupError(f"unknown item: {item_id!r}")
        return item

    def _clone(self, item: CollectionItem, variant: str, quantity: int) -> CollectionItem:
        copy = CollectionItem(
            card_id=item.card_id,
            variant=variant,
            quantity=quantity,
            condition=item.condition,
            acquired_price=item.acquired_price,
            acquired_at=item.acquired_at,
            notes=item.notes,
            own_value=item.own_value,
            own_value_at=item.own_value_at,
            printing_checked_at=item.printing_checked_at,
            location=item.location,
        )
        self.session.add(copy)
        return copy

    def _twin(
        self,
        card_id: str,
        variant: str,
        acquired_price: float | None,
        condition: str | None,
        own_value: float | None,
        location: str | None,
    ) -> CollectionItem | None:
        """A row these copies are interchangeable with."""
        return self.session.scalars(
            select(CollectionItem)
            .where(
                CollectionItem.card_id == card_id,
                CollectionItem.variant == variant,
                CollectionItem.acquired_price == acquired_price,
                CollectionItem.condition == condition,
                CollectionItem.own_value == own_value,
                CollectionItem.location == location,
            )
            .order_by(CollectionItem.id)
        ).first()

    def _find(self, card_id: str, variant: str) -> CollectionItem | None:
        return self.session.scalars(
            select(CollectionItem).where(
                CollectionItem.card_id == card_id,
                CollectionItem.variant == variant,
            )
        ).first()
