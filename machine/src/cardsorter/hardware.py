"""What each side of the machine can do. The simulator and the real machine both offer this.

`start_...` calls return at once; `busy()` says whether anything is still moving.
Sensor readings are None when the sensor does not answer, which always means stop.
"""

from __future__ import annotations

from enum import Enum
from typing import Protocol


class Fault(Exception):
    """The motor board refused or gave up. Its message is for the owner."""


class Hardware(Protocol):
    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...

    def start_home(self) -> None: ...

    #: Raises Fault if a move failed.
    def busy(self) -> bool: ...

    #: False once a stop button or the fuse has cut the 12 V.
    def power(self) -> bool: ...

    #: Tells the motor board that this program is alive.
    def alive(self) -> None: ...

    #: Motors, pump, valve and pushers off, at once.
    def halt(self, reason: str) -> None: ...

    #: Quiet end of a run.
    def rest(self) -> None: ...

    def photo(self) -> bytes: ...


class ArmHardware(Hardware, Protocol):
    def start_move(
        self, *, swing: float | None = None, lift: float | None = None, feed: float | None = None
    ) -> None: ...

    #: Goes down slowly until the cup touches something.
    def start_feel(self) -> None: ...

    #: Height where the last `start_feel` touched, or None if it touched nothing.
    def felt(self) -> float | None: ...

    def suction(self, on: bool) -> None: ...

    def pressure(self) -> float | None: ...

    def weight(self) -> float | None: ...


class BeltHardware(Hardware, Protocol):
    def start_belt(self, distance: float) -> None: ...

    def start_rolls(self, distance: float) -> None: ...

    def start_lift(self, height: float) -> None: ...

    #: Sends a pusher to side 0 or 1, and cuts its signal when it is there.
    def start_pusher(self, bay: int, side: int) -> None: ...

    #: Thickness of what is between the rolls.
    def nip(self) -> float | None: ...

    #: Height of the pile against where the pick rolls want it. Below zero is low.
    def pile(self) -> float | None: ...


class Pick(Enum):
    BUSY = "busy"
    ONE = "one"
    TWO = "two"
    MISSED = "missed"
    #: No cards left in this feeder.
    EMPTY = "empty"


class RingHardware(Hardware, Protocol):
    """Feeders are counted from 0, places and trays from 0 to 19. Trays never leave their order."""

    #: Turns to the ring's one mark, so that every tray stands at its own place again. The pictures of
    #: the empty trays depend on it.
    def start_home(self) -> None: ...

    #: Moves every tray one place on. A ramp closes a tray just before it reaches a feeder.
    def start_step(self) -> None: ...

    #: Lifts the top card of a feeder's pile and holds it.
    def start_pick(self, feeder: int) -> None: ...

    def picked(self, feeder: int) -> Pick | None: ...

    #: Pushes the held card into the tray in front of the feeder.
    def start_load(self, feeder: int) -> None: ...

    #: Whether nothing is left in the rollers after a load.
    def left(self, feeder: int) -> bool | None: ...

    #: Whether the tray ONE PLACE BEFORE a feeder is empty. That is where the sensor fits.
    def tray_empty(self, feeder: int) -> bool | None: ...

    #: The tray under a camera. Without other settings that is one place past each feeder.
    def photo_at(self, camera: int) -> bytes: ...

    #: Opens the tray above this place.
    def start_drop(self, place: int) -> None: ...

    #: Whether cards cover the sensor at three quarters of a bin's height.
    def bin_covered(self, place: int) -> bool | None: ...

    def bin_there(self, place: int) -> bool | None: ...
