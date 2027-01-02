"""What the arm side and the belt side share: watching, waiting, pausing and stopping."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from cardsorter.brain import Answer, Question
from cardsorter.control import Control, State, Stopped
from cardsorter.hardware import Fault, Hardware
from cardsorter.settings import CHECK_ME

TICK = 0.01
#: The motor board may have to restart first.
HOME_TIME = 60.0


@dataclass(frozen=True)
class Sorted:
    """Where a card really went, which can differ from what the app wanted."""

    photo_id: str
    bin: int
    wanted: int
    reason: str | None
    #: Set when the machine itself sent the card to check me, whatever the app said or says later:
    #: "late", "full", "stuck" or "stopped".
    why: str | None = None


class Side:
    move_time_limit = 10.0
    answer_time = 4.0

    def __init__(self, hw: Hardware, control: Control, log: Callable[[Sorted], None] | None = None):
        self._hw, self.control = hw, control
        self._log = log or (lambda card: None)
        self.counts: dict[int, int] = {}

    # -- run ------------------------------------------------------------------

    def run(self) -> None:
        """Works until the hopper is empty or the machine stops. The caller handles Resume."""
        if self.control.state is not State.RUNNING:
            return
        try:
            self._work()
        except Stopped:
            pass
        except Fault as fault:
            self._halt(str(fault))
        except BaseException:
            # A bug, or Ctrl+C: motors off first, then let it surface.
            self._halt("The program failed.")
            raise

    def _work(self) -> None:
        raise NotImplementedError

    def _halt(self, reason: str) -> None:
        self.control.stop(reason)
        self._hw.halt(reason)

    def _stop(self, reason: str) -> None:
        self._halt(reason)
        raise Stopped(reason)

    # -- watch and wait -------------------------------------------------------

    def _no_power(self) -> str:
        return "The power for the motors went off. Was a stop button pressed?"

    def _watch(self) -> None:
        """Runs many times a second, whatever else is going on."""
        self._hw.alive()
        if not self._hw.power():
            self._stop(self._no_power())
        if self.control.state is State.STOPPED:
            self._stop(self.control.reason)

    def _tick(self) -> None:
        self._watch()
        self._hw.sleep(TICK)

    def _wait(self, seconds: float) -> None:
        end = self._hw.now() + seconds
        while self._hw.now() < end:
            self._tick()

    def _finish_moves(
        self, each_tick: Callable[[], None] | None = None, limit: float | None = None
    ) -> None:
        end = self._hw.now() + (limit or self.move_time_limit)
        self._watch()
        while self._hw.busy():
            if each_tick:
                each_tick()
            if self._hw.now() > end:
                self._stop("A move took too long.")
            self._tick()
        self._watch()

    def _pause(self, reason: str | None = None) -> None:
        """Stands still until a person presses Resume."""
        self.control.pause_now(reason)
        while self.control.state is State.PAUSED:
            self._tick()
        self._watch()

    def _answer(self, question: Question) -> Answer:
        end = self._hw.now() + self.answer_time
        while (answer := question.answer()) is None:
            if question.lost():
                self._pause("Lost touch with the card app. Check it, then press Resume.")
                question.again()
                end = self._hw.now() + self.answer_time
            elif self._hw.now() > end:
                return Answer(CHECK_ME, "The app took too long.")
            self._tick()
        return answer

    def _count(self, card: Sorted) -> None:
        self.counts[card.bin] = self.counts.get(card.bin, 0) + 1
        self._log(card)
