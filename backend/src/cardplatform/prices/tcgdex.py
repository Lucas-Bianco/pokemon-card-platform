"""TCGdex: relays TCGplayer (US dollars) and Cardmarket (euros) prices, no key needed.

It is the main source because pokemontcg.io stopped publishing newer prices on
2026-10-15. The two number their sets differently, so a card is only trusted when the
collector number AND the name both agree. Anything else is reported as no price: a
missing price is honest, another card's price is not.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

from cardplatform.config import Settings
from cardplatform.config import settings as default_settings
from cardplatform.prices.provider import PriceProvider, PriceQuote

logger = logging.getLogger(__name__)

# Sets whose TCGdex id cannot be worked out from ours. Matched by set name and then by
# every card's number and name against the whole catalog on 2026-12-23.
_SET_IDS = {
    "base6": "lc", "bp": "bog", "hsp": "hgssp", "pgo": "swsh10.5",
    "tk1a": "tk-ex-latia", "tk1b": "tk-ex-latio", "tk2a": "tk-ex-p", "tk2b": "tk-ex-m",
    "mcd11": "2011bw", "mcd12": "2012bw", "mcd14": "2014xy", "mcd15": "2015xy",
    "mcd16": "2016xy", "mcd17": "2017sm", "mcd18": "2018sm", "mcd19": "2019sm",
    "mcd21": "2021swsh", "mcd22": "2022swsh",
    "sm35": "sm3.5", "sm75": "sm7.5",
    "swsh35": "swsh3.5", "swsh45": "swsh4.5", "swsh45sv": "swsh4.5sv",
    "zsv10pt5": "sv10.5b", "rsv10pt5": "sv10.5w",
    "me55": "30th", "me55c": "30th-c", "fut20": "fut2020",
}  # fmt: skip


@dataclass(frozen=True)
class CardIdentity:
    set_id: str
    number: str
    name: str


def set_id_candidates(set_id: str) -> list[str]:
    """TCGdex ids to try: `sv3pt5` is `sv03.5` there, `xy2` is `xy2`."""
    if set_id in _SET_IDS:
        return [_SET_IDS[set_id]]
    plain = set_id.replace("pt5", ".5")
    match = re.fullmatch(r"([a-z]+)(\d+)(.*)", plain)
    padded = f"{match[1]}{int(match[2]):02d}{match[3]}" if match else plain
    return list(dict.fromkeys([plain, padded]))


def same_name(a: str, b: str) -> bool:
    return _plain_name(a) == _plain_name(b)


def _plain_name(name: str) -> str:
    """Spelling differences between the two catalogs, and nothing more."""
    name = name.replace("★", " star").replace("♂", " m").replace("♀", " f").replace("δ", " delta")
    name = re.sub(r"\(.*?\)", "", name)  # "Boss's Orders (Giovanni)"
    name = re.sub(r"\s+LV\.X$", "", name.strip(), flags=re.IGNORECASE)
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", re.sub(r"^basic ", "", ascii_name))


def _plain_number(number: str) -> str:
    return re.sub(r"0*(\d+)", r"\1", number, count=1).upper()


def _variant(key: str) -> str:
    """`reverse-holofoil` -> `reverseHolofoil`, the names already in the database."""
    first, *rest = key.split("-")
    return first + "".join(part[:1].upper() + part[1:] for part in rest)


def _day(stamp: Any) -> str | None:
    """`2026-12-23T14:33:53Z` -> `2026/12/23`: one price a day, in the older source's format."""
    match = re.match(r"(\d{4})-(\d\d)-(\d\d)", str(stamp or ""))
    return "/".join(match.groups()) if match else None


class TcgdexProvider:
    name = "tcgdex"

    def __init__(
        self, identify: Callable[[str], CardIdentity | None], settings: Settings | None = None
    ) -> None:
        self.settings = settings or default_settings
        self._identify = identify
        # TCGdex card id and name by plain number, per set of ours. None: no such set there.
        self._sets: dict[str, dict[str, tuple[str, str]] | None] = {}
        self.gave_up = False

    def fetch(self, card_id: str) -> list[PriceQuote]:
        self.gave_up = False
        try:
            card = self._identify(card_id)
            their_id = self._find(card) if card else None
            if their_id is None:
                return []
            payload = self._get(f"cards/{their_id}")
            pricing = (payload or {}).get("pricing") or {}
            return self._tcgplayer(card_id, pricing.get("tcgplayer")) + self._cardmarket(
                card_id, pricing.get("cardmarket")
            )
        except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError) as exc:
            logger.warning("tcgdex gave no usable answer for %s: %s", card_id, exc)
            self.gave_up = True
            return []

    def _find(self, card: CardIdentity) -> str | None:
        if card.set_id not in self._sets:
            self._sets[card.set_id] = self._load_set(card.set_id)
        found = (self._sets[card.set_id] or {}).get(_plain_number(card.number))
        if found is None:
            return None
        their_id, their_name = found
        if not same_name(card.name, their_name):
            logger.info("tcgdex %s is %r, ours is %r: skipped", their_id, their_name, card.name)
            return None
        return their_id

    def _load_set(self, set_id: str) -> dict[str, tuple[str, str]] | None:
        for candidate in set_id_candidates(set_id):
            payload = self._get(f"sets/{candidate}")
            if payload is not None:
                return {
                    _plain_number(c["localId"]): (c["id"], c["name"]) for c in payload["cards"]
                }
        return None

    def _get(self, path: str) -> dict[str, Any] | None:
        """The answer, or None for a 404. Raises when there is no answer after 3 tries."""
        url = f"{self.settings.tcgdex_base_url}/{path}"
        for last in (False, False, True):
            try:
                response = httpx.get(url, timeout=self.settings.http_timeout_seconds)
                if response.status_code == 404:
                    return None
                response.raise_for_status()
                return response.json()
            except (httpx.HTTPError, ValueError):
                if last:
                    raise
        return None

    def _tcgplayer(self, card_id: str, block: dict[str, Any] | None) -> list[PriceQuote]:
        if not block or block.get("unit") != "USD":
            return []
        return [
            PriceQuote(
                card_id=card_id,
                source="tcgplayer",
                variant=_variant(key),
                low=values.get("lowPrice"),
                mid=values.get("midPrice"),
                high=values.get("highPrice"),
                market=values.get("marketPrice"),
                source_updated_at=_day(block.get("updated")),
                via=self.name,
            )
            for key, values in block.items()
            if isinstance(values, dict) and values.get("marketPrice")
        ]

    def _cardmarket(self, card_id: str, block: dict[str, Any] | None) -> list[PriceQuote]:
        if not block or block.get("unit") != "EUR" or not block.get("avg"):
            return []
        return [
            PriceQuote(
                card_id=card_id,
                source="cardmarket",
                variant="aggregate",
                low=block.get("low"),
                mid=block.get("trend"),
                market=block.get("avg"),
                source_updated_at=_day(block.get("updated")),
                via=self.name,
            )
        ]


class FirstWithPrice:
    """Ask each source in turn and use the first that has a dollar price. Never mixes two."""

    name = "first-with-price"

    def __init__(self, providers: list[PriceProvider]) -> None:
        self.providers = providers
        self.gave_up = False

    def fetch(self, card_id: str) -> list[PriceQuote]:
        silent = []
        rest: list[PriceQuote] = []
        for provider in self.providers:
            quotes = provider.fetch(card_id)
            silent.append(bool(getattr(provider, "gave_up", False)))
            if any(q.source == "tcgplayer" and q.market for q in quotes):
                self.gave_up = False
                return quotes
            rest = rest or quotes
        # "There is no price" from any source is an answer. Only silence is a failure.
        self.gave_up = all(silent)
        return rest
