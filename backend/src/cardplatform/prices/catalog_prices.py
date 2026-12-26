"""Today's TCGplayer price for every card we can match, from the TCGCSV lists.

One row per printing, replaced each day: `price_snapshots` stays the history of the cards
that are looked at. A price is kept only when the number and the name both agree and it is
clear which version it belongs to. Anything doubtful is left without a price.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from cardplatform.db.models import Card, CatalogPrice

VARIANTS = {
    "Normal": "normal",
    "Holofoil": "holofoil",
    "Reverse Holofoil": "reverseHolofoil",
    "1st Edition": "1stEditionNormal",
    "1st Edition Holofoil": "1stEditionHolofoil",
    "Unlimited": "unlimited",
    "Unlimited Holofoil": "unlimitedHolofoil",
}
# The same cards as Base Set, worth many times more. A photo's number and name fit both.
_SKIP_GROUPS = {1663}
# A group belongs to a set when most of its cards are that set's. Decks and prize packs
# reprint cards from many sets, so they belong to none.
_BELONGS = 0.5


@dataclass(frozen=True)
class CardKey:
    id: str
    set_id: str
    number: str
    name: str


@dataclass(frozen=True)
class CatalogQuote:
    card_id: str
    variant: str
    low: float | None
    mid: float | None
    high: float | None
    market: float | None
    #: The dearest other version sold under the same number, such as a ball pattern.
    other_market: float | None


def number_of(text: str) -> str:
    """ "004/102", "4" and "SWSH004" as "4", "4" and "swsh4"."""
    head = text.split("/")[0].strip().lower()
    return re.sub(r"(?<!\d)0+(?=\d)", "", re.sub(r"[^a-z0-9]", "", head))


def name_of(text: str) -> str:
    """The bare name: no bracketed notes, no " - 123/191", no accents or punctuation."""
    text = re.sub(r"\(.*?\)|\[.*?\]", " ", text)
    text = re.sub(r"\s-\s+[A-Za-z]*\d+[a-z]?(/\S+)?\s*$", " ", text.strip())
    text = text.replace("δ", " ").replace("&", " and ")
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", plain)


def match(
    groups: Iterable[tuple[Mapping[str, Any], list[dict[str, Any]], list[dict[str, Any]]]],
    cards: Iterable[CardKey],
) -> list[CatalogQuote]:
    """`groups` is (group, products, prices) as TCGCSV gives them."""
    by_print: dict[tuple[str, str], list[CardKey]] = defaultdict(list)
    for card in cards:
        by_print[number_of(card.number), name_of(card.name)].append(card)

    found: dict[str, list[tuple[dict[str, Any], list[dict[str, Any]]]]] = defaultdict(list)
    for group, products, prices in groups:
        if group["groupId"] in _SKIP_GROUPS:
            continue
        singles = [(p, n) for p in products if (n := _number(p))]
        hits = [(p, by_print.get((number_of(n), name_of(p["name"])), [])) for p, n in singles]
        in_set = Counter(set_id for _, cs in hits for set_id in {c.set_id for c in cs})
        belongs = {s for s, count in in_set.items() if count >= _BELONGS * len(singles)}
        quotes: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for price in prices:
            quotes[price["productId"]].append(price)
        for product, candidates in hits:
            mine = [c for c in candidates if c.set_id in belongs]
            if len(mine) == 1:
                found[mine[0].id].append((product, quotes[product["productId"]]))
    return [quote for card_id, versions in found.items() for quote in _quotes(card_id, versions)]


def save(
    session: Session,
    groups: Iterable[tuple[Mapping[str, Any], list[dict[str, Any]], list[dict[str, Any]]]],
    updated_at: str,
) -> int:
    """Replace the prices of every card found. The rest keep theirs, with its old date.
    Returns how many cards have a market price. The caller commits."""
    cards = [CardKey(*row) for row in session.execute(
        select(Card.id, Card.set_id, Card.number, Card.name))]  # fmt: skip
    quotes = match(groups, cards)
    stamp = updated_at[:10].replace("-", "/")  # as the other price sources write it
    ids = sorted({q.card_id for q in quotes})
    for start in range(0, len(ids), 500):
        session.execute(
            delete(CatalogPrice).where(CatalogPrice.card_id.in_(ids[start : start + 500]))
        )
    if quotes:
        session.execute(
            insert(CatalogPrice), [{**vars(q), "source_updated_at": stamp} for q in quotes]
        )
    return len({q.card_id for q in quotes if q.market})


def _number(product: Mapping[str, Any]) -> str | None:
    fields = product.get("extendedData") or ()
    return next((f["value"] for f in fields if f["name"] == "Number"), None)


def _quotes(
    card_id: str, versions: list[tuple[dict[str, Any], list[dict[str, Any]]]]
) -> list[CatalogQuote]:
    plain = versions if len(versions) == 1 else [v for v in versions if "(" not in v[0]["name"]]
    if len(plain) != 1:
        return []  # two versions and nothing to say which is the ordinary one
    others = [p["marketPrice"] for v in versions if v is not plain[0] for p in v[1]]
    other = max((p for p in others if p), default=None)
    return [
        CatalogQuote(
            card_id=card_id,
            variant=VARIANTS[price["subTypeName"]],
            # 0 or missing means no sales or listings, which is not a price of $0.
            low=price.get("lowPrice") or None,
            mid=price.get("midPrice") or None,
            high=price.get("highPrice") or None,
            market=price.get("marketPrice") or None,
            other_market=other,
        )
        for price in plain[0][1]
        if price["subTypeName"] in VARIANTS
    ]
