"""The whole machine as its screen and the card app see it: choose, sort, wait for a person, finish."""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from functools import partial

from cardsorter.app import App
from cardsorter.brain import Brain
from cardsorter.control import Control, State
from cardsorter.hardware import RingHardware
from cardsorter.looking import WAYS
from cardsorter.memory import Memory
from cardsorter.ring import RingSorter
from cardsorter.settings import KINDS, RingSettings
from cardsorter.side import Sorted
from cardsorter.teach import BACK, TRAYS, Lesson, Taught

STOPPED_HERE = "Stopped on the screen."
#: A sort the machine does on its own, without the card app. The app numbers its sorts from 1.
BY_ITSELF = 0
#: Messages kept while the app is away. Older ones are no use by then.
KEEP = 50
#: Reports with the same moved card before it gives up: about two minutes.
TELL_TIMES = 60


class Refused(Exception):
    """It can't be done now. The message is for the person at the screen."""


class Machine:
    def __init__(
        self,
        app: App,
        make: Callable[[RingSettings, int | None, list[str]], tuple[RingHardware, Brain]],
        settings: RingSettings | None = None,
        emptied: Callable[[int], None] | None = None,
        memory: Memory | None = None,
        taught: Taught | None = None,
        ring: Callable[[RingSettings], RingHardware] | None = None,
    ) -> None:
        """`make` gives the hardware and the brain for a run, which has no number when the card app has no
        part in it. `emptied` is for the pretend machine.
        With `taught` and `ring`, the cameras can be shown empty trays and card backs, and have to be."""
        self._taught, self._ring = taught, ring
        self._lesson: Lesson | None = None
        self._memory = memory
        self._app, self._make, self._settings = app, make, settings or RingSettings()
        self._emptied = emptied or (lambda number: None)
        self._lock = threading.RLock()
        self._go = threading.Event()
        self._closing = False
        self.control = Control()
        self._sorter: RingSorter | None = None
        self._run: dict | None = None
        self.app_ok: bool | None = None
        self._unheard: deque[dict] = deque(maxlen=KEEP)
        self._recent: deque[dict] = deque(maxlen=6)
        #: Cards it sent to check me on its own, and how often the app was told. By photo.
        self._moved: dict[str, dict] = {}

    # -- the thread that moves things ---------------------------------------------

    def work(self) -> None:
        while not self._closing:
            self._go.wait(0.1)
            self._go.clear()
            lesson, sorter = self._lesson, self._sorter
            if (job := lesson or sorter) is None:
                continue
            if self.control.state is State.RUNNING:
                job.run()
            else:
                job.idle()
                if job is sorter:
                    self._save(sorter)

    def close(self) -> None:
        self._closing = True
        self.control.stop("The program was closed.")
        self._go.set()

    # -- what a person can press ----------------------------------------------------

    def setups(self) -> list[dict]:
        most = len(self._settings.place_of) - 1
        try:
            found, self.app_ok = self._app.setups(), True
        except OSError:
            self.app_ok, found = False, []
        found = [*found, {"id": BY_ITSELF, "name": "Which way up", "piles": list(WAYS)}]
        return [s | {"fits": len(s["piles"]) <= most} for s in found]

    def start(self, setup_id: int, kind: str) -> None:
        with self._lock:
            if self._run:
                raise Refused("It is already sorting something.")
            if self._lesson:
                raise Refused("Finish with the cameras first.")
            if kind not in KINDS:
                raise Refused("Choose raw, sleeved or toploader.")
            setup = next((s for s in self.setups() if s["id"] == setup_id), None)
            if setup is None and self.app_ok is False:
                raise Refused("Can't reach the card app. Check that it is on.")
            if setup is None or not setup["fits"]:
                raise Refused("That sort is gone, or has too many piles for this machine.")
            if self._taught and not self._taught.trays_done:
                raise Refused("Show the cameras the empty trays first.")
            if self._taught and setup_id == BY_ITSELF and not self._taught.backs:
                raise Refused("Show the cameras the back of a card first.")
            if self._taught and not self._taught.measured:
                raise Refused("Show the cameras the back of a raw card first. They use its size to measure.")
            if self._memory and not self._memory.fits(setup["piles"], kind):
                raise Refused("The bins still hold cards from another sort. Empty them all, then say so here.")
            try:
                run_id = None if setup_id == BY_ITSELF else self._app.start(setup_id)
            except OSError as error:
                raise Refused("Can't reach the card app. Check that it is on.") from error
            speed = self._settings.speed
            if kind == "toploader" and speed == "full":
                speed = "quick"
            settings = replace(self._settings, kind=kind, speed=speed)
            hardware, brain = self._make(settings, run_id, setup["piles"])
            self.control = Control()
            self._sorter = RingSorter(
                hardware, brain, self.control, setup["piles"], settings,
                log=partial(self._sorted, run_id), tell=self._tell,
            )
            if self._memory:
                self._memory.restore(self._sorter.bins)
            self._run = {"id": run_id or BY_ITSELF, "name": setup["name"], "kind": kind}
            self._recent.clear()
            self.resume()

    def resume(self) -> None:
        with self._lock:
            if self._sorter is None and self._lesson is None:
                raise Refused("Choose what to sort first.")
            before = self.control.state
            # A paused sorter is still inside `run` and carries on by itself.
            if self.control.resume() and before is not State.PAUSED:
                self._go.set()

    def pause(self, reason: str = "Paused.") -> None:
        self.control.ask_pause(reason)

    def stop(self) -> None:
        self.control.stop(STOPPED_HERE)

    def end(self) -> None:
        """Closes the run, so that another can be chosen."""
        with self._lock:
            if self._run is None:
                return
            if self.control.state in (State.RUNNING, State.PAUSED):
                raise Refused("Stop it first.")
            run_id, self._run, self._sorter = self._run["id"], None, None
        if run_id == BY_ITSELF:
            return
        try:
            self._app.finish(run_id)
        except OSError:
            self.app_ok = False  # The run stays open in the app, where it can be finished by hand.

    def bin(self, number: int, emptied: bool) -> None:
        if self._sorter is None or number not in self._sorter.bins.bins:
            raise Refused("There is no such bin.")
        if emptied:
            self._emptied(number)
        self._sorter.ask("emptied" if emptied else "kept", number)

    def all_emptied(self) -> None:
        """Between two sorts: every bin was emptied, Check me too."""
        with self._lock:
            if self._run:
                raise Refused("Finish this sort first.")
            if self._memory:
                self._memory.emptied()

    # -- showing the cameras something ------------------------------------------------

    def teach(self, what: str, kind: str = "raw") -> None:
        with self._lock:
            if self._taught is None or self._ring is None:
                raise Refused("This machine has no cameras to set up.")
            if self._run or self._lesson:
                raise Refused("Finish what it is doing first.")
            if what not in (TRAYS, BACK) or kind not in KINDS:
                raise Refused("Choose the trays or a card back.")
            if what == BACK and not self._taught.trays_done:
                raise Refused("Show the cameras the empty trays first.")
            if what == BACK and kind != "raw" and not self._taught.measured:
                raise Refused("Start with the back of a raw card. The cameras use its size to measure.")
            settings = replace(self._settings, kind=kind, speed="careful")
            self.control = Control()
            self._lesson = Lesson(self._ring(settings), self.control, self._taught, what, settings)
            self.resume()

    def teach_done(self, keep: bool) -> None:
        """`keep` only matters for a back: whether its pictures are good."""
        with self._lock:
            if (lesson := self._lesson) is None:
                return
            if self.control.state in (State.RUNNING, State.PAUSED):
                raise Refused("Stop it first.")
            if keep and lesson.found:
                try:
                    lesson.keep()
                except OSError as error:
                    raise Refused("It couldn't be saved. Is the memory card full?") from error
            self._lesson = None

    def forget_back(self, name: str) -> None:
        with self._lock:
            if self._run or self._lesson or self._taught is None:
                raise Refused("Finish what it is doing first.")
            self._taught.forget_back(name)

    def picture(self, of: str, which: str) -> bytes | None:
        """A card back: a kept one by its name, or "new" ones by camera, from 0."""
        from cardsorter.eye import as_jpeg

        if of == "new":
            found = self._lesson.found if self._lesson else []
            return as_jpeg(found[int(which)]) if which.isdigit() and int(which) < len(found) else None
        cards = self._taught.backs.get(which) if self._taught else None
        return as_jpeg(cards[0]) if cards else None

    def _cameras(self) -> dict | None:
        taught, lesson = self._taught, self._lesson
        if taught is None:
            return None
        return {
            "trays": taught.trays_done, "trays_at": taught.trays_at, "backs": list(taught.backs),
            "measured": taught.measured,
            "lesson": lesson and {
                "what": lesson.what, "state": self.control.state.value, "reason": self.control.reason,
                "doing": lesson.doing, "found": len(lesson.found),
            },
        }

    def _sorted(self, run_id: int | None, card: Sorted) -> None:
        if run_id is not None and card.why and card.photo_id:
            self._moved[card.photo_id] = {"run_id": run_id, "photo_id": card.photo_id, "why": card.why, "told": 0}
        self._save(self._sorter)

    def _save(self, sorter: RingSorter | None) -> None:
        run = self._run
        if self._memory and sorter and run and sorter is self._sorter:
            self._memory.save(sorter.bins.names, run["kind"], sorter.bins)

    def refilled(self, feeder: int) -> None:
        if self._sorter is None:
            raise Refused("Choose what to sort first.")
        self._sorter.ask("refilled", feeder)

    # -- what others can see ----------------------------------------------------------

    def _tell(self, text: str, urgent: bool) -> None:
        if text == STOPPED_HERE:
            return
        message = {"id": uuid.uuid4().hex, "text": text, "urgent": urgent, "at": time.time()}
        self._unheard.append(message)
        self._recent.appendleft(message)

    def status(self) -> dict:
        control, sorter, run = self.control, self._sorter, self._run
        out = {
            "state": control.state.value if run else "ready",
            "reason": control.reason if run else "",
            "pausing": control.pause_wanted,
            "run": run, "app_ok": self.app_ok,
            "messages": [{"text": m["text"], "at": m["at"]} for m in self._recent],
            "places": self._settings.places, "front": self._settings.front_place,
            "left_in": self._memory.left() if self._memory and not run else [],
            "unsure": bool(self._memory and self._memory.unsure),
            "cameras": self._cameras(),
            "cards": 0, "check_me": 0, "per_hour": None, "bins": [], "feeders": [],
        }
        if not (run and sorter):
            return out
        place_of = self._settings.place_of
        out["bins"] = [
            {
                "number": n, "place": place_of[n], "pile": b.pile,
                "pile_name": None if b.pile is None else sorter.bins.name(b.pile),
                "count": b.count, "holds": sorter.bins.limit,
                "full": b.full, "there": b.there, "ask": b.ask,
            }
            for n, b in sorter.bins.bins.items()
        ]
        out["feeders"] = [
            {"number": i + 1, "place": f.place, "empty": f.empty, "stuck": f.stuck} for i, f in enumerate(sorter.feeders)
        ]
        out["cards"], out["check_me"] = sorter.total, sorter.checked
        times = list(sorter.done_at)
        if control.state is State.RUNNING and len(times) >= 10 and times[-1] > times[0]:
            out["per_hour"] = round((len(times) - 1) / (times[-1] - times[0]) * 3600)
        return out

    def report(self) -> None:
        """Once every few seconds, on its own thread. A message goes again until the app has it."""
        messages, moved = list(self._unheard), list(self._moved.values())[:50]
        try:
            said = self._app.report(
                self.status(), messages, [{k: m[k] for k in ("run_id", "photo_id", "why")} for m in moved])
            heard = set(said.get("heard", []))
            pause = said.get("pause") is True
        except (OSError, ValueError, AttributeError, TypeError):
            self.app_ok = False
            return
        self.app_ok = True
        for message in messages:
            if message["id"] in heard and message in self._unheard:
                self._unheard.remove(message)
        for card in moved:
            # The app may still be working on the photo. One it never got, it will never know.
            card["told"] += 1
            if card["photo_id"] in heard or card["told"] >= TELL_TIMES:
                self._moved.pop(card["photo_id"], None)
        if pause:
            self.pause("Paused from the app.")
