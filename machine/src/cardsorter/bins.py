"""Which bin each pile goes in, and what happens when one is full.

A pile is what the owner sorts by, such as "Fire". It starts in the bin with its own number. Free bins go
to the busiest piles while it runs, so that their cards have a shorter ride, and to a pile whose bins are
full. A card drops in whichever bin of its pile comes first. Two piles never share a bin: a bin only goes
to another pile after the owner says it was emptied.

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
        share_after: int = 0,
        keep_free: int = 0,
        ride: Callable[[set[int]], float] | None = None,
        tell: Callable[[str], None] | None = None,
    ) -> None:
        """`names` are the piles, in the order of their numbers from 1. `ride` says how far a card travels
        to the nearest of some bins; with it, spare bins are shared out after `share_after` cards."""
        self.bins = {n: Bin() for n in numbers}
        self.bins[CHECK_ME].pile = CHECK_ME
        self.names, self.limit = names, limit
        self._spill, self._covered_stops, self._back_for = spill, covered_stops, back_for
        self._tell = tell or (lambda text: None)
        self._using: dict[int, int] = {CHECK_ME: CHECK_ME}
        self._share_after, self._keep_free, self._ride = share_after, keep_free, ride
        #: Cards of each pile so far, whatever happened to its bins.
        self._seen: dict[int, int] = {}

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

    def takes(self, number: int, pile: int) -> bool:
        """Whether a card of this pile may drop in this bin."""
        to = self.bin_for(pile)
        b = self.bins[number]
        return not isinstance(to, Nowhere) and b.pile == self.bins[to].pile and b.there and not b.full

    def share_out(self) -> None:
        """Gives one spare bin to the pile it saves the most travel, now that it is known which are busy."""
        total = sum(self._seen.values())
        if self._ride is None or total < self._share_after:
            return
        spare = [n for n, b in self.bins.items() if n > len(self.names) and b.pile is None and b.there and not b.full]
        if len(spare) <= self._keep_free:
            return
        best, gain = None, 0.0
        for pile, seen in self._seen.items():
            mine = {n for n, b in self.bins.items() if b.pile == pile and b.there and not b.full}
            if not mine:
                continue
            for n in spare:
                saved = seen / total * (self._ride(mine) - self._ride(mine | {n}))
                if saved > gain:
                    best, gain = (pile, n), saved
        if best and gain >= 0.05:
            self.bins[best[1]].pile = best[0]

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
        if b.pile is not None:
            self._seen[b.pile] = self._seen.get(b.pile, 0) + 1
        if b.count >= self.limit and not b.full:
            self._fill(number)

    def _fill(self, number: int) -> None:
        b = self.bins[number]
        b.full = True
        others = [n for n, x in self.bins.items() if b.pile is not None and x.pile == b.pile and x.there and not x.full]
        if others:
            self._tell(f"{self.label(number)} is full. {self.name(b.pile)} keeps going in {self.label(others[0]).lower()}.")
            if self._using.get(b.pile) == number:
                self._using[b.pile] = others[0]

    def sense(self, number: int, covered: bool) -> None:
        """Once per stop of the ring."""
        b = self.bins[number]
        if not b.there:
            return
        b.covered = b.covered + 1 if covered else 0
        if b.covered >= self._covered_stops and not b.full:
            self._fill(number)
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

    def remember(self, number: int, pile: int | None, count: int, full: bool) -> None:
        """How it was before the program stopped."""
        b = self.bins[number]
        b.pile, b.count, b.full, b.ask = pile, count, full, True

    def not_emptied(self, number: int) -> None:
        self.bins[number].ask = False
