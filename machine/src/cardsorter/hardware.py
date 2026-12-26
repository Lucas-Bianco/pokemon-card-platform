"""What each side of the machine can do. The simulator and the real machine both offer this.

`start_...` calls return at once; `busy()` says whether anything is still moving.
Sensor readings are None when the sensor does not answer, which always means stop.
"""

from __future__ import annotations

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
