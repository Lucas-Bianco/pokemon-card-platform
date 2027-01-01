"""Which bin a card goes in.

Bins are tried in order and the first one that wants the card gets it. A bin wants a card
when every condition on it holds; one with no conditions takes anything. Bin 0 is "check
me": it gets every card that cannot be placed for certain, never a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CHECK_ME = 0
#: The machine has 20 places, and one of them is "check me".
MAX_BINS = 19

Kind = Literal["Pokémon", "Trainer", "Energy"]
EnergyType = Literal[
    "Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting",
    "Darkness", "Metal", "Dragon", "Fairy", "Colorless",
]  # fmt: skip


class Bin(BaseModel):
    """One bin: its name and what it takes. An empty condition does not count."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=40)
    #: Worth this much or more, in dollars.
    min_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    #: Worth less than this.
    max_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    set_ids: list[str] = Field(default=[], max_length=300)
    kinds: list[Kind] = []
    types: list[EnergyType] = []
    #: Only cards not in the collection, nor already kept for this reason in the run.
    not_owned: bool = False

    @field_validator("name")
    @classmethod
    def _named(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a bin needs a name")
        return value.strip()

    @model_validator(mode="after")
    def _possible(self) -> Bin:
        if None not in (self.min_price, self.max_price) and self.min_price >= self.max_price:
            raise ValueError("the lowest price must be under the highest")
        return self

    @property
    def by_price(self) -> bool:
        return self.min_price is not None or self.max_price is not None


@dataclass(frozen=True)
class Facts:
    set_id: str
    kind: str | None
    types: list[str] | None
    owned: bool


@dataclass(frozen=True)
class Placed:
    bin: int
    #: Why it is in "check me"; None in any other bin.
    reason: str | None = None


def needs_price(bins: list[Bin]) -> bool:
    return any(b.by_price for b in bins)


def place(bins: list[Bin], card: Facts, prices: dict[str, float | None]) -> Placed:
    """The bin for a card, given what each printing it could be is worth.

    A photo does not show which printing a card is. When that would change the bin, the
    owner has to say.
    """
    answers = {_place_one(bins, card, price) for price in prices.values() or [None]}
    if len(answers) == 1:
        return answers.pop()
    if any(a.reason == "no_price" for a in answers):
        return Placed(CHECK_ME, "no_price")
    return Placed(CHECK_ME, "printing")


def _place_one(bins: list[Bin], card: Facts, price: float | None) -> Placed:
    for number, wanted in enumerate(bins, start=1):
        fits = _fits(wanted, card, price)
        if fits is True:
            return Placed(number)
        if fits is not False:
            return Placed(CHECK_ME, fits)
    return Placed(CHECK_ME, "no_bin")


def _fits(wanted: Bin, card: Facts, price: float | None) -> bool | str:
    """Yes, no, or the reason that nobody can tell."""
    if wanted.set_ids and card.set_id not in wanted.set_ids:
        return False
    if wanted.kinds and card.kind is not None and card.kind not in wanted.kinds:
        return False
    if wanted.not_owned and card.owned:
        return False
    if wanted.types:
        if card.types is None and card.kind in ("Trainer", "Energy"):
            return False
        if card.types is not None and not set(card.types) & set(wanted.types):
            return False
    if price is not None:
        if wanted.min_price is not None and price < wanted.min_price:
            return False
        if wanted.max_price is not None and price >= wanted.max_price:
            return False
    if (wanted.kinds and card.kind is None) or (wanted.types and card.types is None):
        return "no_type"
    if wanted.by_price and price is None:
        return "no_price"
    return True
