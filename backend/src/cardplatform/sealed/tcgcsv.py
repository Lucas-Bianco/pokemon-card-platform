"""Every sealed Pokemon product on TCGplayer, and every card's price, from TCGCSV.

TCGCSV (https://tcgcsv.com) republishes TCGplayer's own product and price lists once a day and
is free to use. Its rules: a named User-Agent, a pause between requests, one sync a day, and
never a request on behalf of someone looking at a page. So `sync_sealed` runs from the daily
jobs or the `sync-sealed` command, and the app reads only its own table.

What it does not have: store prices (`msrp`) and whether something is still printed. Those stay
empty for its rows. Rows are added and updated, never deleted.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy.orm import Session

from cardplatform.db.models import SealedProduct
from cardplatform.prices import catalog_prices

log = logging.getLogger(__name__)

SOURCE = "tcgplayer"
_BASE = "https://tcgcsv.com"
_POKEMON = 3
_PAUSE = 0.1
# A single card (or an online code card) carries at least one of these; a sealed product none.
_CARD_FIELDS = {"Number", "Rarity", "HP", "Card Type", "Stage"}

# First match wins, so a case of tins is a case and a blister with a tin in it is a blister.
_TYPES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (kind, re.compile(pattern, re.I))
    for kind, pattern in (
        ("case", r"\bcases?\b|\bdisplay\b(?! box)"),
        ("blister", r"\bblisters?\b"),
        ("etb", r"trainer box"),
        ("booster_box", r"booster (display )?box"),
        ("tin", r"\btins?\b"),
        ("premium_bundle", r"bundle|premium"),
        ("collection_box", r"\bpack (hanger )?box\b"),
        ("booster_pack", r"\bpacks?\b|sleeved booster"),
        ("deck", r"\bdecks?\b|academy|first battle|starter|trainer kit|classic|toolkit"),
        ("collection_box", r"collection|\bbox\b|chest|showcase|calendar|collector|build & battle"),
    )
)  # fmt: skip

_ERAS: tuple[tuple[str, str], ...] = (
    ("2025-09-26", "Mega Evolution"),
    ("2023-03-31", "Scarlet & Violet"),
    ("2019-11-15", "Sword & Shield"),
    ("2017-02-03", "Sun & Moon"),
    ("2013-11-08", "XY"),
    ("2011-04-25", "Black & White"),
    ("2010-02-01", "HeartGold & SoulSilver"),
    ("2009-02-11", "Platinum"),
    ("2007-05-01", "Diamond & Pearl"),
    ("2003-06-18", "EX"),
    ("2002-09-15", "e-Card"),
    ("2002-05-24", "Legendary Collection"),
    ("2000-12-16", "Neo"),
    ("2000-08-14", "Gym"),
    ("1999-01-09", "Base"),
)


class TcgCsvClient:
    def __init__(self, client: httpx.Client | None = None, pause: float = _PAUSE) -> None:
        self._client = client or httpx.Client(
            base_url=_BASE, headers={"User-Agent": "cardplatform/0.1"}, timeout=30
        )
        self._pause = pause

    def updated_at(self) -> str:
        return self._get("/last-updated.txt").text.strip()

    def groups(self) -> list[dict[str, Any]]:
        return self._results(f"/tcgplayer/{_POKEMON}/groups")

    def products(self, group_id: int) -> list[dict[str, Any]]:
        return self._results(f"/tcgplayer/{_POKEMON}/{group_id}/products")

    def prices(self, group_id: int) -> list[dict[str, Any]]:
        return self._results(f"/tcgplayer/{_POKEMON}/{group_id}/prices")

    def _results(self, path: str) -> list[dict[str, Any]]:
        return self._get(path).json()["results"]

    def _get(self, path: str) -> httpx.Response:
        for attempt in (1, 2, 3):
            time.sleep(self._pause * attempt**3)
            try:
                response = self._client.get(path)
                response.raise_for_status()
                return response
            except httpx.HTTPError:
                if attempt == 3:
                    raise
        raise AssertionError("unreachable")


@dataclass(frozen=True)
class SealedSync:
    added: int
    updated: int
    priced: int
    failed_groups: int
    groups: int
    cards_priced: int = 0

    @property
    def ok(self) -> bool:
        """Mostly silent means the source is down: worth another try before tomorrow."""
        return self.failed_groups * 2 <= self.groups


def is_sealed(product: dict[str, Any]) -> bool:
    return not _CARD_FIELDS & {field["name"] for field in product.get("extendedData") or ()}


def product_type(name: str) -> str:
    return next((kind for kind, pattern in _TYPES if pattern.search(name)), "other")


def era_of(released: str | None) -> str | None:
    return next((era for start, era in _ERAS if released and released >= start), None)


def _set_name(group: str) -> str:
    """ "SV05: Temporal Forces" and "XY - Evolutions" without the code in front."""
    return re.sub(r"^(?:(?:SV|SWSH|ME)\w{0,2}: |(?:SM|XY) - )", "", group)


def sync_sealed(open_session: Callable[[], Session], client: TcgCsvClient) -> SealedSync:
    """Read everything first, then write once, so a slow download never holds the database."""
    updated_at = client.updated_at()
    groups = client.groups()
    rows: list[dict[str, Any]] = []
    lists = []
    failed = 0
    for group in groups:
        try:
            products = client.products(group["groupId"])
            prices = client.prices(group["groupId"]) if products else []
        except (httpx.HTTPError, ValueError, KeyError):
            log.warning("sealed products: no answer for %s", group.get("name"), exc_info=True)
            failed += 1
            continue
        lists.append((group, products, prices))
        rows += _rows(group, [p for p in products if is_sealed(p)], prices, updated_at)

    added = updated = 0
    with open_session() as session:
        for row in rows:
            known = session.get(SealedProduct, row["slug"])
            if known is None:
                session.add(SealedProduct(**row))
                added += 1
            else:
                for column, value in row.items():
                    setattr(known, column, value)
                updated += 1
        cards_priced = catalog_prices.save(session, lists, updated_at)
        session.commit()
    return SealedSync(
        added=added,
        updated=updated,
        priced=sum(row["market_price"] is not None for row in rows),
        failed_groups=failed,
        groups=len(groups),
        cards_priced=cards_priced,
    )


def _rows(
    group: dict[str, Any],
    products: Iterable[dict[str, Any]],
    prices: Iterable[dict[str, Any]],
    updated_at: str,
) -> list[dict[str, Any]]:
    # A group with no release date is given the day the list was made.
    released: str | None = (group.get("publishedOn") or "")[:10]
    if not released or released == updated_at[:10]:
        released = None
    by_id = {p["productId"]: p for p in prices}
    return [
        {
            "slug": f"tcg-{p['productId']}",
            "tcgplayer_id": p["productId"],
            "name": " ".join(p["name"].split()),
            "set_name": _set_name(group["name"]),
            "era": era_of(released),
            "product_type": product_type(p["name"]),
            "source_url": p.get("url"),
            "image_url": p.get("imageUrl") if p.get("imageCount") else None,
            "released_at": released,
            "source": SOURCE,
            # 0 or missing means nobody has sold or listed one, which is not a price of $0.
            "market_price": (by_id.get(p["productId"]) or {}).get("marketPrice") or None,
            "low_price": (by_id.get(p["productId"]) or {}).get("lowPrice") or None,
            "price_updated_at": updated_at,
        }
        for p in products
    ]
