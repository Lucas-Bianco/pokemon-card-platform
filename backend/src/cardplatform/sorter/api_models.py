"""What the sorter endpoints take and return."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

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
    #: The bin for a card that the machine couldn't put there itself.
    belongs_in: str | None = None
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


# -- the machine -------------------------------------------------------------


class MachineRun(BaseModel):
    id: int
    name: str = Field(max_length=60)
    kind: str = Field(max_length=20)


class MachineBin(BaseModel):
    number: int
    #: None is a free bin; 0 is "check me". Several bins can hold one pile.
    pile: int | None
    pile_name: str | None = Field(max_length=60)
    count: int
    holds: int
    full: bool
    there: bool
    ask: bool


class MachineStatus(BaseModel):
    """What the machine says about itself. Anything else it sends is ignored."""

    state: Literal["ready", "running", "paused", "stopped", "finished"]
    reason: str = Field(max_length=300)
    pausing: bool = False
    run: MachineRun | None
    cards: int
    check_me: int
    per_hour: int | None
    bins: list[MachineBin] = Field(max_length=64)


class MachineMessage(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=300)
    #: The machine waits for a person, or is done.
    urgent: bool = False


class MachineMoved(BaseModel):
    """A card the machine sent to "check me" on its own, whatever it was told."""

    run_id: int
    photo_id: str = Field(min_length=1, max_length=64)
    why: Literal["late", "full", "stuck", "stopped"]


class MachineReport(BaseModel):
    status: MachineStatus
    messages: list[MachineMessage] = Field(default=[], max_length=100)
    moved: list[MachineMoved] = Field(default=[], max_length=100)


class MachineReply(BaseModel):
    #: Messages by id and moved cards by photo. What is missing should come again.
    heard: list[str]
    pause: bool
