"""The arm side: one card at a time from the hopper to a bin, held by suction.

The camera looks at the top card while the arm is away, so the app thinks while the arm moves.
"""

from __future__ import annotations

from collections.abc import Callable

from cardsorter.brain import Answer, Brain, Question
from cardsorter.control import Control
from cardsorter.hardware import ArmHardware
from cardsorter.settings import CHECK_ME, ArmSettings
from cardsorter.side import HOME_TIME, Side, Sorted


class ArmSorter(Side):
    def __init__(
        self,
        hw: ArmHardware,
        brain: Brain,
        control: Control,
        settings: ArmSettings | None = None,
        log: Callable[[Sorted], None] | None = None,
    ) -> None:
        super().__init__(hw, control, log)
        self._hw: ArmHardware = hw
        self._brain = brain
        self._s = settings or ArmSettings()
        self.move_time_limit, self.answer_time = self._s.move_time_limit, self._s.answer_time
        self._swing = self._lift = self._feed = 0.0
        self._holding = False
        self._raise_pile_by = 0.0

    # -- moves ----------------------------------------------------------------

    def _go(
        self, *, swing: float | None = None, lift: float | None = None, feed: float | None = None
    ) -> None:
        s = self._s
        if swing is not None and swing != self._swing:
            if min(self._lift, self._lift if lift is None else lift) < s.travel_height:
                self._stop("The arm tried to turn while it was down.")
        if feed is not None and not 0 <= feed <= s.feed_top:
            self._stop("The feed lift was sent past its end.")
        before = self._weight() if feed is not None else 0.0
        self._hw.start_move(swing=swing, lift=lift, feed=feed)

        def nothing_in_the_way() -> None:
            if abs(self._weight() - before) > s.feed_weight_change:
                self._stop("Something pressed on the card tray while it moved.")

        self._finish_moves(nothing_in_the_way if feed is not None else None)
        self._swing = self._swing if swing is None else swing
        self._lift = self._lift if lift is None else lift
        self._feed = self._feed if feed is None else feed

    def _weight(self) -> float:
        grams = self._hw.weight()
        if grams is None:
            self._stop("The scale doesn't answer.")
        return grams

    def _pressure(self) -> float:
        kpa = self._hw.pressure()
        if kpa is None:
            self._stop("The suction sensor doesn't answer.")
        return kpa

    def _watch(self) -> None:
        super()._watch()
        kpa = self._pressure()
        if kpa < self._s.suction_too_strong:
            self._stop("The suction is too strong for cards. Open the needle valve a little.")
        if self._holding and kpa > self._s.suction_grip / 2:
            self._holding = False
            self._stop("The arm lost a card on the way. Find it before you go on.")

    # -- one run --------------------------------------------------------------

    def _work(self) -> None:
        s, hw = self._s, self._hw
        self._holding = False
        hw.suction(False)
        hw.start_home()
        self._finish_moves(limit=HOME_TIME)
        self._swing, self._lift, self._feed = 0.0, s.travel_height, 0.0
        self._go(swing=s.bins_at[CHECK_ME])
        question = self._look()
        while question is not None:
            answer = self._take(question)
            question = self._lay(answer, question.photo_id)
            self._full_or_paused()
        self.control.finish("The hopper is empty.")
        hw.rest()

    def _look(self) -> Question | None:
        """Photographs the top card. The arm must be out of the camera's way."""
        self._wait(self._s.settle_time)
        if self._weight() < self._s.tray_empty_below:
            return None
        return self._brain.ask(self._hw.photo())

    def _take(self, question: Question) -> Answer:
        """Lifts one card, and says which bin it goes in."""
        s, hw = self._s, self._hw
        self._go(swing=s.hopper_at)
        for _ in range(s.picks_before_help):
            before = self._weight()
            self._go(lift=s.pick_height + s.feel_from)
            hw.start_feel()
            self._finish_moves()
            touched = hw.felt()
            if touched is None:
                self._stop("The arm went all the way down and felt no card.")
            self._lift = touched
            gripped = self._grip()
            self._go(lift=min(touched + s.lift_off, s.travel_height))
            self._wait(s.settle_time)
            taken = before - self._weight()
            if gripped and taken > 0.5 * s.card.weight:
                self._holding = True
                if self._lift < s.travel_height:
                    self._go(lift=s.travel_height)
                self._raise_pile_by = max(0.0, s.pick_height - touched)
                if taken > 1.5 * s.card.weight:
                    return Answer(CHECK_ME, "More than one card came up.")
                answer = self._answer(question)
                return Answer(CHECK_ME, "No card in the photo.") if answer.empty else answer
            hw.suction(False)
            self._wait(s.release_time)
            # A pile that sits low is the usual cause.
            low = s.pick_height - touched
            self._go(lift=s.travel_height)
            if low > 0:
                self._go(feed=min(s.feed_top, self._feed + min(low, s.feed_step)))
        # The pause leaves the card in the hopper. The same photo still fits it.
        self._park("The arm couldn't pick up the top card. Straighten the pile, then press Resume.")
        return self._take(question)

    def _grip(self) -> bool:
        self._hw.suction(True)
        end = self._hw.now() + self._s.suction_time
        while self._hw.now() < end:
            if self._pressure() <= self._s.suction_grip:
                return True
            self._tick()
        return False

    def _lay(self, answer: Answer, photo_id: str) -> Question | None:
        s, hw = self._s, self._hw
        target = answer.bin if answer.bin in s.bins_at else CHECK_ME
        up = min(s.feed_top, self._feed + min(self._raise_pile_by, s.feed_step))
        self._go(swing=s.bins_at[target], feed=up)
        question = self._look()
        # The pile in the bin grows, so lay each card a little higher.
        self._go(lift=s.place_height + self.counts.get(target, 0) * s.card.thickness)
        self._holding = False
        hw.suction(False)
        self._wait(s.release_time)
        end = hw.now() + 1.0
        while self._pressure() < s.suction_grip / 4:
            if hw.now() > end:
                self._stop("The cup won't let go of the card. Check the air valve.")
            self._tick()
        self._count(Sorted(photo_id, target, answer.bin, answer.reason))
        self._go(lift=s.travel_height)
        return question

    def _full_or_paused(self) -> None:
        full = [b for b, n in self.counts.items() if n >= self._s.card.arm_bin_full]
        if full:
            names = " and ".join("Check me" if b == CHECK_ME else f"bin {b}" for b in sorted(full))
            self._park(f"Empty {names}, then press Resume.")
            for b in full:
                self.counts[b] = 0
        elif self.control.pause_wanted:
            self._park()

    def _park(self, reason: str | None = None) -> None:
        """Out of the way, over Check me, until someone presses Resume."""
        self._go(lift=self._s.travel_height)
        self._go(swing=self._s.bins_at[CHECK_ME])
        self._pause(reason)
