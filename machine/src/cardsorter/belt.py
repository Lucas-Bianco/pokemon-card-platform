"""The belt side: a roller feeder drops cards on a belt, and pushers sweep them into bins.

The belt stands still whenever a card lands, is photographed or is pushed, so where each card lies
never depends on timing. All of that happens during the same stop: the pushers are as far apart as
the cards, and work while the next card comes out of the feeder.

A pusher rests at one side of the belt and pushes toward the other. To push the same way twice it
first has to cross back, and it may only do that while no card is under it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from cardsorter.brain import Answer, Brain, Question
from cardsorter.control import Control
from cardsorter.hardware import BeltHardware
from cardsorter.settings import CHECK_ME, BeltSettings
from cardsorter.side import HOME_TIME, Side, Sorted


@dataclass
class _Riding:
    #: None for two cards at once. They are not one card, so the app is not asked.
    question: Question | None
    answer: Answer | None = None
    asked_at: float = 0.0
    at: float = 0.0
    #: Two cards may lie one behind the other, and need more room.
    extra: float = 0.0


class BeltSorter(Side):
    def __init__(
        self,
        hw: BeltHardware,
        brain: Brain,
        control: Control,
        settings: BeltSettings | None = None,
        log: Callable[[Sorted], None] | None = None,
    ) -> None:
        super().__init__(hw, control, log)
        self._hw: BeltHardware = hw
        self._brain = brain
        self._s = settings or BeltSettings()
        self._s.check()
        self.move_time_limit, self.answer_time = self._s.move_time_limit, self._s.answer_time
        self._cards: list[_Riding] = []
        self._sides = [0] * len(self._s.bays)
        #: Pushers on their way: when each is there, and the card it takes along.
        self._swinging: dict[int, tuple[float, _Riding | None]] = {}
        self._lift = 0.0
        self._empty = False
        self._no_card = 0

    # -- sensors --------------------------------------------------------------

    def _nip(self) -> float:
        value, (low, high) = self._hw.nip(), self._s.nip_range
        if value is None or not low <= value <= high:
            self._stop("The card thickness sensor reads nonsense or doesn't answer.")
        return value

    def _pile(self) -> float:
        value, (low, high) = self._hw.pile(), self._s.pile_range
        if value is None or not low <= value <= high:
            self._stop("The pile height sensor reads nonsense or doesn't answer.")
        return value

    # -- one run --------------------------------------------------------------

    def _work(self) -> None:
        """After a stop nobody knows where the cards are, so the owner clears the belt first."""
        self._cards, self._lift, self._empty, self._no_card = [], 0.0, False, 0
        self._swinging = {}
        if self._nip() > self._s.card_seen * self._s.card.thickness:
            self._stop("There is a card between the feed rolls. Take it out first.")
        self._hw.start_home()
        self._finish_moves(limit=HOME_TIME)
        self._sides = [0] * len(self._s.bays)
        for bay in range(len(self._sides)):
            self._hw.start_pusher(bay, 0)
        self._wait(self._s.push_time)
        self._finish_moves()
        while True:
            self._read_answers()
            self._push_and_cross()
            if self.control.pause_wanted:
                self._hold()
                continue
            if self._may_feed():
                self._feed()
                continue
            if self._swinging:
                self._tick()
                continue  # A pusher that just pushed may have to cross back before the belt moves.
            if self._empty and not self._cards:
                break
            distance = self._how_far()
            if distance > 0:
                self._ride(distance)
            else:
                self._tick()
        self.control.finish("The hopper is empty. If cards are left in it, press Resume.")
        self._hw.rest()

    # -- cards on the belt ----------------------------------------------------

    def _read_answers(self) -> None:
        for card in self._cards:
            if card.answer is not None:
                continue
            card.answer = card.question.answer()
            if card.answer is None and card.question.lost():
                self._hold("Lost touch with the card app. Check it, then press Resume.")
                card.question.again()
                card.asked_at = self._hw.now()
            elif card.answer is None and self._hw.now() - card.asked_at > self._s.answer_time:
                card.answer = Answer(CHECK_ME, "The app took too long.")
            elif card.answer is not None and card.answer.empty:
                self._cards.remove(card)
                self._stop("A card left the rolls, but the camera sees none. Look for it.")
            elif card.answer is not None and card.answer.bin > self._s.bins:
                card.answer = Answer(CHECK_ME, "The app named a bin the belt doesn't have.")

    def _bay_for(self, card: _Riding) -> tuple[int, int] | None:
        if card.answer is None or card.answer.bin == CHECK_ME:
            return None
        return self._s.bay_of(card.answer.bin)

    def _next_for(self, bay: int) -> tuple[_Riding, int] | None:
        """The first card still on its way to this pusher, and the side it is pushed to."""
        for card in self._cards:  # furthest along first
            goal = self._bay_for(card)
            if goal and goal[0] == bay and card.at <= self._s.bays[bay] + self._s.push_tolerance:
                return card, goal[1]
        return None

    def _clear(self, bay: int, but: _Riding | None = None) -> bool:
        center = self._s.bays[bay]
        return all(abs(c.at - center) >= self._room(c) - 0.01 for c in self._cards if c is not but)

    def _gap(self) -> float:
        """How far the last card must be before the next may land. In whole steps, see `bays`."""
        return self._s.pitch * (2 if self._cards[-1].extra else 1)

    def _room(self, card: _Riding) -> float:
        return self._s.clear_of_pusher + card.extra

    def _push_and_cross(self, may_pause: bool = True) -> None:
        """Starts everything the pushers can do while the belt stands here. Doesn't wait for them."""
        s = self._s
        self._arrive()
        for bay, center in enumerate(s.bays):
            coming = None if bay in self._swinging else self._next_for(bay)
            if coming is None:
                continue
            card, side = coming
            taken = None
            if abs(card.at - center) <= s.push_tolerance:
                if self._sides[bay] == side:
                    # Should not happen. Let it ride to "check me" and push nothing.
                    card.answer = Answer(CHECK_ME, "The pusher was on the wrong side.")
                    continue
                if not self._clear(bay, but=card):
                    card.answer = Answer(CHECK_ME, "Two stuck cards were too close to it.")
                    continue
                if self._over_full(card.answer.bin):
                    if not may_pause:
                        continue
                    self._hold(f"Empty bin {card.answer.bin}, then press Resume.", card.answer.bin)
                taken = card
            elif self._sides[bay] == side and self._clear(bay):
                side = 1 - side
            else:
                continue
            self._hw.start_pusher(bay, side)
            self._sides[bay] = side
            self._swinging[bay] = (self._hw.now() + s.push_time, taken)

    def _arrive(self) -> None:
        for bay, (there_at, card) in list(self._swinging.items()):
            if self._hw.now() < there_at:
                continue
            del self._swinging[bay]
            if card:
                self._cards.remove(card)
                self._done(card, card.answer.bin)

    def _over_full(self, number: int) -> bool:
        return self.counts.get(number, 0) >= self._s.card.belt_bin_full

    def _done(self, card: _Riding, number: int) -> None:
        self._count(
            Sorted(
                card.question.photo_id if card.question else "",
                number,
                card.answer.bin,
                card.answer.reason,
            )
        )

    def _how_far(self) -> float:
        """How far the belt may go before something has to happen."""
        s = self._s
        stops: list[float] = []
        for card in self._cards:
            if card.answer is None:
                # Unknown cards wait in front of the first pusher, so that it can still cross.
                stops.append(s.bays[0] - s.clear_of_pusher - card.at)
                continue
            goal = self._bay_for(card)
            stops.append((s.bays[goal[0]] if goal else s.end) - card.at)
        for bay, center in enumerate(s.bays):
            coming = self._next_for(bay)
            if coming and self._sides[bay] == coming[1]:
                # This pusher has to cross. Stop as soon as the last card is past it.
                ahead = [
                    center + self._room(c) - c.at
                    for c in self._cards
                    if coming[0].at < c.at < center + self._room(c) - 0.01
                ]
                if ahead:
                    stops.append(max(ahead))
        if not self._empty and self._cards:
            gap = self._gap() - self._cards[-1].at
            if gap > 0:
                stops.append(gap)
        return max(0.0, min(stops)) if stops else 0.0

    def _ride(self, distance: float) -> None:
        self._hw.start_belt(distance)
        self._finish_moves()
        for card in self._cards:
            card.at += distance
        for card in [c for c in self._cards if c.at >= self._s.end - 0.01]:
            if self._over_full(CHECK_ME):
                self._hold("Empty Check me, then press Resume.", CHECK_ME)
            self._cards.remove(card)
            self._done(card, CHECK_ME)

    # -- feeding --------------------------------------------------------------

    def _may_feed(self) -> bool:
        if self._empty or not self._cards:
            return not self._empty
        return self._cards[-1].at >= self._gap() - 0.01

    def _raise_pile(self) -> bool:
        """Keeps the pile under the pick rolls. False when the hopper is empty.

        An empty hopper looks like a low pile, so the end of the lift's travel is what tells.
        """
        while self._pile() < self._s.pile_low:
            if self._lift >= self._s.lift_top:
                return False  # Or it was loaded too full. `finish` tells the owner to look.
            self._lift = min(self._s.lift_top, self._lift + self._s.lift_step)
            self._hw.start_lift(self._lift)
            self._finish_moves()
        return True

    def _feed(self) -> None:
        s = self._s
        if not self._raise_pile():
            self._empty = True
            return
        thickest = [0.0]

        def feel() -> None:
            thickest[0] = max(thickest[0], self._nip())
            self._push_and_cross(may_pause=False)

        seen = s.card_seen * s.card.thickness
        self._hw.start_rolls(s.feed_length)
        self._finish_moves(feel)
        for _ in range(s.nudges):
            if self._nip() <= seen:
                break
            self._hw.start_rolls(s.nudge_length)
            self._finish_moves(feel)
        if self._nip() > seen:
            self._stop("A card is stuck in the feed rolls. Take it out by hand.")
        if thickest[0] <= seen:
            self._no_card += 1
            if self._no_card >= s.feeds_before_help:
                self._no_card = 0
                self._hold("No card came out of the feeder. Straighten the pile, then press Resume.")
            return
        self._no_card = 0
        self._wait(s.settle_time)
        if thickest[0] > s.two_cards * s.card.thickness:
            both = Answer(CHECK_ME, "Two cards came out together.")
            self._cards.append(_Riding(None, both, extra=s.card_length))
        else:
            question = self._brain.ask(self._hw.photo())
            self._cards.append(_Riding(question, asked_at=self._hw.now()))

    def _hold(self, reason: str | None = None, emptied: int | None = None) -> None:
        """Pauses with the cards where they are. The lift goes down, so that it is safe to load."""
        while self._swinging:
            self._tick()
            self._arrive()
        self._lift = 0.0
        self._hw.start_lift(0.0)
        self._finish_moves()
        self._pause(reason)
        if emptied is not None:
            self.counts[emptied] = 0
        self._empty = False
        now = self._hw.now()
        for card in self._cards:
            card.asked_at = now
