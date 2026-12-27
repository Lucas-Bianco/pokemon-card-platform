"""Which bin each pile goes in, and what happens when one is full.

A pile is what the owner sorts by, such as "Fire". It starts in the bin with its own number. When that
bin is full the pile moves to a free one, so a big stack of one thing takes several bins. Two piles never
share a bin: a bin only goes to another pile after the owner says it was emptied.

A bin is full when enough cards were dropped in it, or when its sensor stays covered. Either is enough.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from cardsorter.settings import CHECK_ME


class Nowhere(Enum):
    #: Every bin is taken or full.
    NO_BIN = "no bin"
    #: The pile's bin was taken out and is not back yet.
    OUT = "out"


@dataclass
class Bin:
    pile: int | None = None
    count: int = 0
    full: bool = False
    there: bool = True
    #: Put back, but it was not full, so nobody knows whether it was emptied.
    ask: bool = False
    covered: int = 0
    back_since: float | None = None


class Bins:
    def __init__(
        self,
        numbers: list[int],
        names: list[str],
        limit: int,
        *,
        spill: bool = False,
        covered_stops: int = 3,
        back_for: float = 0.5,
        tell: Callable[[str], None] | None = None,
    ) -> None:
        """`names` are the piles, in the order of their numbers from 1."""
        self.bins = {n: Bin() for n in numbers}
        self.bins[CHECK_ME].pile = CHECK_ME
        self.names, self.limit = names, limit
        self._spill, self._covered_stops, self._back_for = spill, covered_stops, back_for
        self._tell = tell or (lambda text: None)
        self._using: dict[int, int] = {CHECK_ME: CHECK_ME}

    def name(self, pile: int) -> str:
        return "Check me" if pile == CHECK_ME else self.names[pile - 1]

    @staticmethod
    def label(number: int) -> str:
        return "Check me" if number == CHECK_ME else f"Bin {number}"

    # -- where a card goes ----------------------------------------------------

    def bin_for(self, pile: int) -> int | Nowhere:
        mine = [n for n, b in self.bins.items() if b.pile == pile and not b.full]
        here = [n for n in mine if self.bins[n].there]
        if here:
            now = self._using.get(pile)
            self._using[pile] = now if now in here else here[0]
            return self._using[pile]
        if mine:
            return Nowhere.OUT
        if (free := self._free_for(pile)) is None:
            if self._spill and pile != CHECK_ME:
                return self.bin_for(CHECK_ME)
            return Nowhere.NO_BIN
        before = self._using.get(pile)
        self.bins[free].pile, self._using[pile] = pile, free
        if before is not None:
            self._tell(f"{self.label(before)} is full. {self.name(pile)} now goes in bin {free}.")
        return free

    def last_room(self) -> dict[int, int]:
        """Cards that still fit, for piles in use that could not move to another bin."""
        out: dict[int, int] = {}
        for b in self.bins.values():
            if b.pile is not None and not b.full:
                out[b.pile] = out.get(b.pile, 0) + self.limit - b.count
        return {pile: room for pile, room in out.items() if self._free_for(pile) is None}

    def _free_for(self, pile: int) -> int | None:
        free = [n for n, b in self.bins.items() if b.pile is None and b.there and not b.full]
        if pile in free:
            return pile
        spare = [n for n in free if n > len(self.names)]
        # Then the bin of a pile that has had no card yet. It gets another one if it needs it.
        return min(spare) if spare else max(free, default=None)

    # -- what happened to a bin -------------------------------------------------

    def dropped(self, number: int) -> None:
        b = self.bins[number]
        b.count += 1
        if b.count >= self.limit:
            b.full = True

    def sense(self, number: int, covered: bool) -> None:
        """Once per stop of the ring."""
        b = self.bins[number]
        if not b.there:
            return
        b.covered = b.covered + 1 if covered else 0
        if b.covered >= self._covered_stops and not b.full:
            b.full = True
            if b.count < self.limit / 2:
                self._tell(
                    f"{self.label(number)} looks full after only {b.count} cards. "
                    "A card may be standing up in it."
                )

    def present(self, number: int, there: bool, covered: bool, now: float) -> None:
        """Often, also while the machine is paused."""
        b = self.bins[number]
        if not there:
            b.there, b.back_since = False, None
        elif not b.there:
            b.back_since = now if b.back_since is None else b.back_since
            if now - b.back_since >= self._back_for:
                self._put_back(b, covered)

    def _put_back(self, b: Bin, covered: bool) -> None:
        b.there, b.back_since, b.covered = True, None, 0
        # The machine stops a few cards before the last bin is full, so nearly full counts too.
        if (b.full or b.count >= 0.8 * self.limit) and not covered:
            # It keeps its pile, so that a card left in it is still in the right place.
            b.full, b.count = False, 0
        elif b.count and not b.full:
            b.ask = True

    def emptied(self, number: int, covered: bool) -> bool:
        """The owner says so. The sensor may disagree."""
        if covered:
            return False
        b = self.bins[number]
        b.count, b.full, b.covered, b.ask = 0, False, 0, False
        if number != CHECK_ME:
            if self._using.get(b.pile) == number:
                del self._using[b.pile]
            b.pile = None
        return True

    def not_emptied(self, number: int) -> None:
        self.bins[number].ask = False
