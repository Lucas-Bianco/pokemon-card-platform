"""The tray ring: feeders lay cards in trays, and each tray opens above its card's bin.

The ring moves one place and stands still. During a stop, trays above the right bin open, feeders fill
empty trays, and cameras photograph what was loaded one stop earlier. A card whose answer is late just
goes round again. Taking a bin out cuts the motors' power, because a hand may be in the hole.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from cardsorter.bins import Bins, Nowhere
from cardsorter.brain import Answer, Brain, Question
from cardsorter.control import Control, State
from cardsorter.hardware import Pick, RingHardware
from cardsorter.settings import CHECK_ME, RingSettings
from cardsorter.side import HOME_TIME, Side, Sorted


@dataclass
class _Card:
    question: Question | None = None
    answer: Answer | None = None
    asked_at: float = 0.0


@dataclass
class _Tray:
    card: _Card | None = None
    open: bool = False
    #: The photo of the card it let go of last, in case it didn't.
    last: Question | None = None
    #: Times it kept a card it should have dropped.
    stuck: int = 0
    #: It opened after the last sensor that could tell whether it let go of its card.
    unseen: bool = False


@dataclass
class _Feeder:
    place: int
    #: BUSY while it lifts a card, ONE or TWO while it holds one, None while it does nothing.
    hand: Pick | None = None
    since: float = 0.0
    misses: int = 0
    empty: bool = False
    #: It is left out because it kept missing. There are still cards in it.
    stuck: bool = False


class RingSorter(Side):
    def __init__(
        self,
        hw: RingHardware,
        brain: Brain,
        control: Control,
        names: list[str],
        settings: RingSettings | None = None,
        log: Callable[[Sorted], None] | None = None,
        tell: Callable[[str, bool], None] | None = None,
    ) -> None:
        """`tell` gets messages for the owner, and whether the machine waits for them."""
        super().__init__(hw, control, log)
        self._hw: RingHardware = hw
        self._brain = brain
        self._s = s = settings or RingSettings()
        s.check()
        self.move_time_limit, self.answer_time = s.move_time_limit, s.answer_time
        self._place_of = s.place_of
        if len(names) >= len(self._place_of):
            raise ValueError(f"this machine has {len(self._place_of) - 1} bins, and one for check me")
        self._tell = tell or (lambda text, urgent: None)
        self.bins = Bins(
            list(self._place_of), names, s.bin_full, spill=s.spill,
            covered_stops=s.covered_stops, back_for=s.back_for,
            share_after=s.share_after, keep_free=s.keep_free, ride=s.ride, tell=lambda text: self._tell(text, False),
        )
        self.feeders = [_Feeder(place) for place in s.feeders]
        self._trays: list[_Tray] = []
        self._moved = 0
        self._no_card = self._late = 0
        self.done_at: deque[float] = deque(maxlen=60)
        self._asks: deque[tuple[str, int]] = deque()
        #: Cards that went to check me, wherever its pile is now.
        self.checked = 0
        self._photos: list[tuple[int, _Tray]] = []
        #: Photos of cards that were in trays when it stopped. Without a photo it is "".
        self._left: list[str] = []
        self._photos_from = self._clear_at = 0.0

    @property
    def total(self) -> int:
        return sum(list(self.counts.values()))

    # -- from the screen, on another thread --------------------------------------

    def ask(self, what: str, number: int) -> None:
        """"emptied" or "kept" with a bin number, or "refilled" with a feeder."""
        self._asks.append((what, number))

    def _do_asks(self) -> None:
        while self._asks:
            what, number = self._asks.popleft()
            if what == "refilled" and 0 <= number < len(self.feeders):
                self.feeders[number].empty = self.feeders[number].stuck = False
                self.feeders[number].misses = 0
            elif number not in self.bins.bins:
                continue
            elif what == "kept":
                self.bins.not_emptied(number)
            elif what == "emptied" and not self.bins.emptied(
                number, self._hw.bin_covered(self._place_of[number]) is not False
            ):
                self._tell(f"{self.bins.label(number)} still looks full. Look for a card standing up.", False)

    def idle(self) -> None:
        """While it is stopped or finished: that is when people empty bins. Moves nothing."""
        for number, place in self._place_of.items():
            there, covered = self._hw.bin_there(place), self._hw.bin_covered(place)
            if there is not None and covered is not None:
                self.bins.present(number, there, covered, self._hw.now())
        self._do_asks()
        self._hw.sleep(0.05)

    # -- sensors --------------------------------------------------------------

    def _tick(self) -> None:
        self._look_for_bins()
        self._do_asks()
        self._photograph()
        super()._tick()

    def _covered(self, number: int) -> bool:
        covered = self._hw.bin_covered(self._place_of[number])
        if covered is None:
            self._stop(f"The sensor of {self.bins.label(number)} doesn't answer.")
        return covered

    def _look_for_bins(self) -> None:
        for number, place in self._place_of.items():
            there = self._hw.bin_there(place)
            if there is None:
                self._stop(f"The switch of {self.bins.label(number)} doesn't answer.")
            if not there:
                self._stop(self._no_power())
            if not self.bins.bins[number].there:
                self.bins.present(number, there, self._covered(number), self._hw.now())

    # -- one run --------------------------------------------------------------

    def _work(self) -> None:
        self._left += [t.card.question.photo_id if t.card.question else "" for t in self._trays if t.card]
        self._begin()
        self.checked += len(self._left)
        while self._left:
            self.bins.dropped(CHECK_ME)
            self._count(Sorted(
                self._left.pop(0), CHECK_ME, CHECK_ME, "It was in a tray when the machine stopped.", "stopped"))
        while True:
            self._read_answers()
            self._drop_load_and_photograph()
            if self._finished():
                if not (stuck := [i for i, f in enumerate(self.feeders, 1) if f.stuck]):
                    break
                self._hold(
                    f"Feeder {stuck[0]} still has cards it couldn't pick up. "
                    "Press the red button, then straighten the pile."
                )
            if not self._stand_still():
                self._step()
        text = f"Done. {self.total:,} cards sorted, {self.checked:,} in Check me."
        self.control.finish(text)
        self._tell(text, True)
        self._hw.rest()

    def _begin(self) -> None:
        """Finds the ring's mark, and empties whatever is in the trays."""
        self._trays, self._photos = [_Tray() for _ in range(self._s.places)], []
        self._moved, self._no_card, self._late = 0, 0, 0
        self._start_feeders()
        # A bin pushed in just before Resume was pressed still has to count as back.
        self._wait(self._s.back_for + 0.1)
        self._see_rollers_empty()
        self._hw.start_home()
        self._finish_moves(limit=HOME_TIME)
        self._clear_trays()

    def _finished(self) -> bool:
        return all(f.empty and f.hand is None for f in self.feeders) and not any(
            t.card for t in self._trays
        )

    def _clear_trays(self) -> None:
        """After a stop nobody knows what is in the trays, so whatever it is goes to check me."""
        for _ in range(self._s.places):
            self._need_check_me()
            self._hw.start_drop(self._s.check_place)
            self._wait(self._s.drop_time)
            self._finish_moves()
            self._opened(self._s.check_place)
            self._step(look=False)

    def _need_check_me(self) -> None:
        while not self.bins.bins[CHECK_ME].there or self._covered(CHECK_ME):
            self._hold("Empty Check me and put it back, then press Resume.")

    def _hold(self, reason: str | None = None) -> None:
        if reason:
            self._tell(reason, True)
        self._pause(reason)
        # A bin pushed in just before Resume was pressed still has to count as back.
        self._wait(self._s.back_for + 0.1)
        now = self._hw.now()
        for tray in self._trays:
            if tray.card:
                tray.card.asked_at = now
        for feeder in self.feeders:
            feeder.empty, feeder.stuck, feeder.misses = False, False, 0

    def _halt(self, reason: str) -> None:
        someone_is_there = self.control.state is State.PAUSED
        super()._halt(reason)
        if not someone_is_there:
            self._tell(reason, True)

    def _no_power(self) -> str:
        for number, place in self._place_of.items():
            if self._hw.bin_there(place) is False:
                return f"{self.bins.label(number)} is out. Put it back, press START, then press Resume."
        return "The motors have no power. Was the red button pressed? Press START, then press Resume."

    # -- the ring ---------------------------------------------------------------

    def _at(self, place: int) -> _Tray:
        return self._trays[(place - self._moved) % self._s.places]

    def _step(self, look: bool = True) -> None:
        self._hw.start_step()
        self._finish_moves()
        self._moved += 1
        for feeder in self.feeders:
            self._at(feeder.place).open = False
            self._check_tray(feeder, look)

    def _opened(self, place: int) -> None:
        tray = self._at(place)
        tray.open, tray.unseen = True, True

    def _check_tray(self, feeder: _Feeder, look: bool) -> None:
        """The sensor is one place before the feeder, so that the tray arrives there known."""
        tray = self._at(feeder.place - 1)
        empty = self._hw.tray_empty(self.feeders.index(feeder))
        if empty is None:
            self._stop("The sensor that looks into the trays doesn't answer.")
        if empty:
            tray.unseen = False
        if not look:
            return
        if tray.card and empty:
            self._stop("A card fell out of its tray. Look for it, press START, then press Resume.")
        if tray.card is None and not empty:
            tray.stuck, tray.unseen = tray.stuck + 1, False
            tray.card = _Card(tray.last, Answer(CHECK_ME, "A tray didn't let go of it.", why="stuck"))
            if tray.stuck >= 2:
                tray.stuck = 0
                self._hold(f"A tray doesn't open well. It is one place before feeder {self.feeders.index(feeder) + 1}. "
                    "Press the red button before you reach in.")

    # -- answers ------------------------------------------------------------------

    def _read_answers(self) -> None:
        for tray in self._trays:
            card = tray.card
            if card is None or card.answer or card.question is None:
                continue
            card.answer = card.question.answer()
            if card.answer is None and card.question.lost():
                self._hold("Lost touch with the card app. Check it, then press Resume.")
                card.question.again()
                card.asked_at = self._hw.now()
            elif card.answer is None and self._hw.now() - card.asked_at > self._s.answer_time:
                card.answer = Answer(CHECK_ME, "The app took too long.", why="late")
                self._late += 1
                if self._late >= self._s.late_before_help:
                    self._late = 0
                    self._hold("The card app is too slow. Check the computer it runs on, then press Resume.")
            elif card.answer and card.answer.bin > len(self.bins.names):
                card.answer = Answer(CHECK_ME, "The app named a pile this run doesn't have.")
            elif card.answer and card.answer.empty:
                self._no_card, self._late = self._no_card + 1, 0
                if self._no_card >= self._s.blind_before_help:
                    self._no_card = 0
                    self._hold("The camera sees no cards. Check its light and lens, then press Resume.")
            elif card.answer:
                self._no_card = self._late = 0

    def _homeless(self) -> list[int]:
        """Piles of cards in trays that no bin is left for."""
        return [
            t.card.answer.bin for t in self._trays
            if t.card and t.card.answer and self.bins.bin_for(t.card.answer.bin) is Nowhere.NO_BIN
        ]

    def _may_feed(self) -> bool:
        return not self.control.pause_wanted and not self._homeless() and self._nearly_full() is None

    def _nearly_full(self) -> int | None:
        """A pile that can't move on, and whose room could be used up by the cards under way."""
        if self._s.spill:
            return None
        coming = sum(f.hand is not None for f in self.feeders)
        for pile, room in self.bins.last_room().items():
            under_way = sum(
                t.card is not None and (t.card.answer is None or t.card.answer.bin == pile) for t in self._trays
            )
            if room <= under_way + max(coming, len(self.feeders)):
                return pile
        return None

    def _stand_still(self) -> bool:
        """Whether to wait for a person. Only once every tray is empty, or holds a card without a bin:
        taking a bin out cuts the power, and then whatever is in a tray ends up in check me."""
        homeless = self._homeless()
        if sum(t.card is not None for t in self._trays) > len(homeless):
            return False
        full = homeless[0] if homeless else self._nearly_full()
        if full is not None:
            self._hold(
                f"No bin left for {self.bins.name(full)}. Empty a bin, put it back, "
                "press START, then press Resume."
            )
        elif self.control.pause_wanted:
            self._hold()
        else:
            return False
        return True

    # -- one stop -----------------------------------------------------------------

    def _drop_load_and_photograph(self) -> None:
        drops: list[tuple[_Tray, int]] = []
        started = self._hw.now()
        for number, place in self._place_of.items():
            tray = self._at(place)
            if tray.card and tray.card.answer and self.bins.takes(number, tray.card.answer.bin):
                self._hw.start_drop(place)
                drops.append((tray, number))
        self._photos = [
            (i, tray)
            for i, place in enumerate(self._s.camera_places)
            if (tray := self._at(place)).card
            and tray.card.question is None
            and tray.card.answer is None
        ]
        self._photos_from = started + self._s.settle_time
        loads = self._load()
        loading = self._hw.now()
        for feeder in loads:
            self._at(feeder.place).card = _Card(
                answer=Answer(CHECK_ME, "Two cards came out together.") if feeder.hand is Pick.TWO else None
            )
        still = [started + self._s.drop_time] * bool(drops) + [loading + self._s.load_time] * bool(loads)
        self._wait(max(still, default=0.0) - loading, loads)
        while self._photos:
            self._tick()
        self._see_cards_leave(loads)
        self._finish_moves()
        for tray, number in drops:
            card, tray.card, tray.last = tray.card, None, tray.card.question
            in_check_me = self.bins.bins[number].pile == CHECK_ME
            tray.open = tray.unseen = True
            self.bins.dropped(number)
            self.done_at.append(self._hw.now())
            self.checked += in_check_me
            self._count(
                Sorted(
                    card.question.photo_id if card.question else "",
                    number, card.answer.bin, card.answer.reason,
                    card.answer.why or ("full" if in_check_me and card.answer.bin != CHECK_ME else None),
                )
            )
        for number in self.bins.bins:
            self.bins.sense(number, self._covered(number))
        self.bins.share_out()
        self._pick()

    def _wait(self, seconds: float, loads: list[_Feeder] | None = None) -> None:
        """Feeders in `loads` go for their next card as soon as the last one has left their rollers."""
        end = self._hw.now() + seconds
        while loads and self._hw.now() < end:
            self._tick()
            if self._let_go(loads):
                break
        super()._wait(end - self._hw.now())

    def _see_rollers_empty(self) -> None:
        """Before the ring moves for the first time."""
        end = self._hw.now() + self._s.leave_time_limit
        for i in range(len(self.feeders)):
            while (left := self._hw.left(i)) is False and self._hw.now() < end:
                self._tick()
            if left is None:
                self._stop(f"The card sensor of feeder {i + 1} doesn't answer.")
            if not left:
                self._stop(
                    f"A card is stuck in the rollers of feeder {i + 1}. "
                    "Take it out, press START, then press Resume."
                )

    def _let_go(self, loads: list[_Feeder]) -> bool:
        """Looks once at every feeder that is still letting go of a card. True when all have."""
        for feeder in list(loads):
            i = self.feeders.index(feeder)
            left = self._hw.left(i)
            if left is None:
                self._stop(f"The card sensor of feeder {i + 1} doesn't answer.")
            if left:
                loads.remove(feeder)
                feeder.hand, self._clear_at = None, self._hw.now() + self._s.clear_time
                self._pick()
        return not loads

    def _see_cards_leave(self, loads: list[_Feeder]) -> None:
        """A card still in the rollers would be bent if the ring moved."""
        end = self._hw.now() + self._s.leave_time_limit
        while not self._let_go(loads):
            if self._hw.now() > end:
                self._stop(
                    f"A card is stuck in the rollers of feeder {self.feeders.index(loads[0]) + 1}. "
                    "Take it out, press START, then press Resume."
                )
            self._tick()
        # The sensor sits just outside the tray, so the card still has a few millimeters to go.
        self._wait(self._clear_at - self._hw.now())

    def _photograph(self) -> None:
        """While feeders and trays work: they are other trays than the ones under a camera."""
        if self._photos and self._hw.now() >= self._photos_from:
            photos, self._photos = self._photos, []
            for i, tray in photos:
                number = next(n for n, t in enumerate(self._trays) if t is tray)
                tray.card.question = self._brain.ask(self._hw.photo_at(i), i, number)
                tray.card.asked_at = self._hw.now()

    def _start_feeders(self) -> None:
        for f in self.feeders:
            f.hand, f.misses, f.empty, f.stuck = None, 0, False, False

    def _pick(self) -> None:
        """Lets idle feeders lift the next card, and looks how the others are doing."""
        for i, f in enumerate(self.feeders):
            if f.hand is Pick.BUSY:
                said = self._hw.picked(i)
                if said is None:
                    self._stop(f"The card sensor of feeder {i + 1} doesn't answer.")
                if said is Pick.BUSY:
                    if self._hw.now() - f.since > self._s.pick_time_limit:
                        self._stop(f"Feeder {i + 1} got stuck while lifting a card.")
                elif said is Pick.MISSED:
                    f.hand, f.misses = None, f.misses + 1
                    if f.misses >= self._s.misses_before_help:
                        if all(x.empty for x in self.feeders if x is not f):
                            self._hold(
                                f"Feeder {i + 1} can't pick up a card. "
                                "Press the red button, then straighten the pile."
                            )
                        else:
                            f.empty = f.stuck = True
                            self._tell(
                                f"Feeder {i + 1} can't pick up a card. The others keep going. "
                                "Press Pause before you straighten its pile.", True
                            )
                elif said is Pick.EMPTY:
                    f.hand, f.empty = None, True
                    if not all(x.empty for x in self.feeders):
                        self._tell(f"Feeder {i + 1} is empty. The others keep going.", False)
                else:
                    f.hand, f.misses = said, 0
            if f.hand is None and not f.empty and self._may_feed():
                self._hw.start_pick(i)
                f.hand, f.since = Pick.BUSY, self._hw.now()

    def _load(self) -> list[_Feeder]:
        """Lets every feeder that holds a card fill the empty tray in front of it. Waits for one only when
        few cards are on their way: otherwise turning on brings those closer to their bins."""
        while True:
            self._pick()
            if not self._may_feed():
                return []
            could = [
                f for f in self.feeders
                if f.hand is not None and not (t := self._at(f.place)).card and not t.open and not t.unseen
            ]
            ready = [f for f in could if f.hand is not Pick.BUSY]
            if ready or not could or sum(t.card is not None for t in self._trays) >= self._s.go_on_with:
                break
            self._tick()
        for f in ready:
            self._hw.start_load(self.feeders.index(f))
        return ready
