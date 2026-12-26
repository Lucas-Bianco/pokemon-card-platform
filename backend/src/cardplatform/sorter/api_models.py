"""What the sorter endpoints take and return."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from cardplatform.sorter.rules import MAX_BINS, Bin


class SetupIn(BaseModel):
    name: str = Field(max_length=60)
    bins: list[Bin] = Field(min_length=1, max_length=MAX_BINS)

    @field_validator("name")
    @classmethod
    def _named(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a setup needs a name")
        return value.strip()


class SetupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    bins: list[Bin]


class RunIn(BaseModel):
    setup_id: int


class SettleIn(BaseModel):
    card_id: str
    #: Which printing it is, when the owner says so.
    variant: str | None = None


class CollectIn(BaseModel):
    #: Only these bins; all of them when left out.
    bins: list[int] | None = None


class CollectedOut(BaseModel):
    cards: int


class SorterCardOut(BaseModel):
    card_id: str
    name: str
    set_name: str
    number: str
    image_small: str | None


class PrintingOut(BaseModel):
    variant: str
    price: float | None


class SortedCardOut(BaseModel):
    """`bin` is where the card goes; 0 is "check me", and `reason` says why."""

    id: int
    photo_id: str
    bin: int
    bin_name: str
    reason: str | None
    card: SorterCardOut | None
    variant: str | None
    #: US dollars, with the day the price is from. None is unknown, never zero.
    price: float | None
    price_updated_at: str | None
    settled: bool
    in_collection: bool
    has_photo: bool
    #: Filled only for a card in "check me".
    candidates: list[SorterCardOut] = []
    printings: list[PrintingOut] = []


class RunOut(BaseModel):
    id: int
    name: str
    bins: list[Bin]
    started_at: datetime
    finished_at: datetime | None
    #: Cards in each bin; index 0 is "check me".
    counts: list[int]


class RunDetailOut(RunOut):
    cards: list[SortedCardOut]
