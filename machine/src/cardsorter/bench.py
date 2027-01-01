"""Test programs for the bench: one tray over one bin (step 2) and one feeder (step 2B).

Run it without an order to see them all. `--pretend` tries any of them without hardware.
NOT TRIED ON REAL HARDWARE YET. It is not a safety device: pull the plug before reaching in.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from cardsorter.hardware import Fault

FOLDER = Path.home() / "sorter-bench"

#: What the speed simulation counted on. `READY` is from a free feeder to a card held in its rollers.
READY, LEAVE = 1.3, 0.27
MISS_SHARE, DOUBLE_SHARE = 0.05, 0.004
CAUGHT_SHARE, FALSE_SHARE = 0.98, 0.01

#: Pi pins (GPIO numbers) of the reflective sensors.
BIN_EYE, HELD_EYE, PILE_EYE = 17, 27, 22
TRAY_CHANNEL = 0


class Stop(Exception):
    """Lucas typed q."""


class Desk:
    """Questions and answers, and a folder where every result is kept."""

    def __init__(self, folder: Path = FOLDER, ask: Callable[[str], str] = input,
                 say: Callable[..., None] = print) -> None:
        self.folder, self._ask, self.say = folder, ask, say
        folder.mkdir(parents=True, exist_ok=True)

    def ask(self, question: str) -> str:
        answer = self._ask(question + " ").strip().lower()
        if answer == "q":
            raise Stop
        return answer

    def number(self, question: str) -> int | None:
        while True:
            answer = self.ask(question)
            if not answer:
                return None
            if answer.isdigit():
                return int(answer)
            self.say("Type a number, or just Enter to skip.")

    def log(self, name: str, **row: object) -> None:
        """Saved after every single try, so that a crash loses nothing."""
        path = self.folder / f"{name}.csv"
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            if new:
                writer.writerow(["when", *row])
            writer.writerow([datetime.now().isoformat(timespec="milliseconds"), *row.values()])

    def saved(self) -> dict:
        path = self.folder / "positions.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def save(self, **values: int) -> None:
        # Written beside the old file first, so that pulling the plug can't leave half of it.
        path, fresh = self.folder / "positions.json", self.folder / "positions.new"
        fresh.write_text(json.dumps(self.saved() | values, indent=1))
        fresh.replace(path)

    def verdict(self, good: bool, text: str) -> bool:
        self.say(("PASS  " if good else "FAIL  ") + text)
        return good


def teach(desk: Desk, move: Callable[[int], None], names: dict[str, str]) -> None:
    """Finds servo positions by hand. `names` is letter to saved name."""
    desk.say("The servo goes to the middle now. Keep its arm OFF until it has stopped there.")
    desk.ask("Enter when the arm is off.")
    at = 1500
    move(at)
    keys = ", ".join(f"{letter} = save as {name.split('_')[1]}" for letter, name in names.items())
    missing = set(names.values())
    while missing:
        answer = desk.ask(f"[{at}] + or - (10), ++ or -- (50), {keys}, q = stop:")
        if answer in names:
            desk.save(**{names[answer]: at})
            missing.discard(names[answer])
            desk.say(f"Saved {at}.")
        elif answer and set(answer) in ({"+"}, {"-"}) and len(answer) <= 2:
            step = (10 if len(answer) == 1 else 50) * (1 if answer[0] == "+" else -1)
            at = min(2400, max(600, at + step))
            move(at)


# ---- Step 2: one tray ----


class TrayRig(Protocol):
    def move(self, pulse: int) -> None: ...

    def limp(self) -> None: ...

    def covered(self) -> bool: ...

    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...


class PiTray:
    def __init__(self) -> None:
        from cardsorter.pi import I2C, Servos, eye

        self._servos, self._eye = Servos(I2C()), eye(BIN_EYE)

    def move(self, pulse: int) -> None:
        self._servos.go(TRAY_CHANNEL, pulse)

    def limp(self) -> None:
        self._servos.off(TRAY_CHANNEL)

    def covered(self) -> bool:
        return self._eye()

    now = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)


class Tray:
    #: Long enough for a small servo to get there.
    PUSH, BACK = 0.3, 0.3

    def __init__(self, desk: Desk, rig: TrayRig) -> None:
        self.desk, self.rig = desk, rig

    def teach(self) -> None:
        desk = self.desk
        desk.say("Rest: the arm is clear of the tray's screw. Open: it has just pushed the latch free.")
        try:
            teach(desk, self.rig.move, {"r": "tray_rest", "o": "tray_open"})
        finally:
            self.rig.limp()

    def push(self) -> None:
        places = self.desk.saved()
        if not {"tray_rest", "tray_open"} <= places.keys():
            raise Fault("Run `tray-teach` first, so that I know how far the servo has to go.")
        try:
            self.rig.move(places["tray_open"])
            self.rig.sleep(self.PUSH)
            self.rig.move(places["tray_rest"])
            self.rig.sleep(self.BACK)
        finally:
            self.rig.limp()

    def open_many(self, times: int = 200) -> bool:
        good = done = 0
        try:
            for i in range(1, times + 1):
                self.desk.ask(f"{i} of {times}. Close the tray, then Enter.")
                self.push()
                ok = self.desk.ask("Did it open? Enter = yes, n = no:") != "n"
                good, done = good + ok, done + 1
                self.desk.log("tray-open", number=i, opened=ok)
        except Stop:
            pass
        return self.desk.verdict(good == done >= times, f"opened {good} of {done} (wanted {times} of {times})")

    def drop(self, times: int = 20) -> None:
        """For filming, and for the landing test."""
        kind = self.desk.ask("What are you dropping (raw, sleeved, toploader)?")
        for i in range(1, times + 1):
            self.desk.ask(f"{kind} {i} of {times}. Lay a card in the closed tray, start filming, then Enter.")
            for left in (3, 2, 1):
                self.desk.say(left)
                self.rig.sleep(1)
            self.push()
            self.desk.log("tray-drop", kind=kind, number=i)
        self.desk.say("Count frames from the flap's first move until the whole card is below the tray.")
        frames = self.desk.number("Slowest card, in frames at 240 a second:")
        if frames is None:
            return
        self.desk.log("tray-frames", kind=kind, slowest=frames, seconds=round(frames / 240, 3))
        if frames <= 84:
            self.desk.verdict(True, f"{frames / 240:.2f} s is quick enough for full speed (0.35 s)")
        else:
            self.desk.verdict(frames <= 108, f"{frames / 240:.2f} s. Only the slower speeds allow up to 0.45 s")

    def fill(self, limit: int = 1000) -> None:
        """Counts cards until the sensor at three quarters stays covered."""
        kind = self.desk.ask("What are you dropping (raw, sleeved, toploader)?")
        for i in range(1, limit + 1):
            self.desk.ask(f"Card {i}: lay it in, close the tray, then Enter.")
            self.push()
            # A card falling past covers it for a moment. Only a full bin keeps it covered.
            looks = []
            for _ in range(10):
                looks.append(self.rig.covered())
                self.rig.sleep(0.05)
            if all(looks):
                self.desk.log("bin-full", kind=kind, cards=i)
                self.desk.say(f"Full at {i} cards. Is it about three quarters full? Send me the number.")
                return

    def empty_check(self, each: int = 20) -> bool:
        """The sensor that has to tell an empty tray from one with a card in it."""
        wrong = done = 0
        cases = [("an EMPTY tray", False), ("a raw card, back up", True), ("a raw card, front up", True),
                 ("a card in a BLACK sleeve", True), ("a card in a SHINY sleeve", True)]
        try:
            for what, card in cases:
                for i in range(1, each + 1):
                    self.desk.ask(f"{what}, {i} of {each}. Put it there fresh, then Enter.")
                    seen = self.rig.covered()
                    done, wrong = done + 1, wrong + (seen is not card)
                    self.desk.log("tray-empty", what=what, card=card, seen=seen)
                    if seen is not card:
                        self.desk.say("  WRONG: it " + ("sees a card" if seen else "sees nothing"))
        except Stop:
            pass
        return self.desk.verdict(wrong == 0 and done == each * len(cases), f"{wrong} wrong of {done}")


# ---- Step 2B: one feeder ----


@dataclass(frozen=True)
class Times:
    """Everything that can be tuned. Seconds, and mm of card through the rollers."""

    down: float = 0.28  # the lever's way down
    grip: float = 0.10  # the cup sits on the card
    up: float = 0.32  # and back up, slower, so that a second card can fall off
    vent: float = 0.05  # the cup lets go after the rollers have started
    pull: float = 30.0  # from the cup into the rollers, until the sensor sees the card
    push: float = 110.0  # a whole card out again: 88 mm, and some to spare
    slow: float = 150.0  # roller speed for `pull`
    fast: float = 350.0  # roller speed for `push`


@dataclass(frozen=True)
class Pass:
    #: None: no card came.
    ready: float | None
    #: How long the card before this one took to leave. None if there was none.
    left: float | None
    #: The pile sensor saw the top card.
    pile_ok: bool


class FeederRig(Protocol):
    def move(self, pulse: int) -> None: ...

    #: The pump is only for picks. A hand can feed the rollers without it.
    def start(self, pump: bool = True) -> None: ...

    def rest(self) -> None: ...

    #: One card to the rollers. Pushes out the one before it first, if there is one.
    def pick(self, held: bool) -> Pass: ...

    #: Pushes the held card out.
    def clear(self) -> None: ...

    def held(self) -> bool: ...

    def pile(self) -> bool: ...

    #: Average of the double-card sensor, in volts, while the rollers turn.
    def rise(self) -> float: ...

    def turn(self, distance: float) -> None: ...


class KlipperFeeder:
    """The real one. The motor board plays each pick by itself as one script, because Klipper waits a quarter
    of a second whenever it starts from rest. Commands sent one by one would each pay for that."""

    def __init__(self, places: dict, times: Times = Times(), link=None, held=None, pile=None, volts=None,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> None:
        from cardsorter.klipper import Link

        if held is None or pile is None:
            from cardsorter.pi import eye
        self._link, self._p, self.t = link or Link.connect(), places, times
        self.held, self.pile = held or eye(HELD_EYE), pile or eye(PILE_EYE)
        self._volts, self._now, self._sleep = volts, clock, sleep
        self._at = 0.0

    def _play(self, *lines: str):
        # The timer stops everything if this program dies in the middle.
        return self._link.run("\n".join(["UPDATE_DELAYED_GCODE ID=deadman DURATION=15", *lines, "M400"]))

    def _wait(self, job, look: Callable[[float], None] = lambda now: None, limit: float = 12.0) -> None:
        start = self._now()
        while not job.done.is_set():
            now = self._now()
            look(now)
            if now - start > limit:
                self.halt()
                raise Fault("The motor board didn't answer in time.")
            self._sleep(0.001)
        if job.error:
            raise Fault(f"The motor board said: {job.error}")

    def _lever(self, name: str) -> str:
        if name not in self._p:
            raise Fault("Run `feeder-teach` first, so that I know where up and down are.")
        return f"SET_SERVO SERVO=lever WIDTH={self._p[name] / 1e6:.6f}"

    def _rolls(self, distance: float, speed: float, wait: bool = True) -> str:
        self._at += distance
        return (f"MANUAL_STEPPER STEPPER=rolls MOVE={self._at:.2f} SPEED={speed:.0f}" + ("" if wait else " SYNC=0"))

    def halt(self) -> None:
        self._link.ask("emergency_stop")

    def move(self, pulse: int) -> None:
        self._wait(self._play(f"SET_SERVO SERVO=lever WIDTH={pulse / 1e6:.6f}"))
        self._quiet()

    def _quiet(self) -> None:
        """Before anything that waits for a person. They may take longer than the timer."""
        self._link.run("UPDATE_DELAYED_GCODE ID=deadman DURATION=0")

    def start(self, pump: bool = True) -> None:
        self._at = 0.0
        air = ["SET_PIN PIN=pump VALUE=1", "G4 P1000"] if pump else []
        self._wait(self._play("SET_PIN PIN=valve VALUE=0", self._lever("lever_up"), "G4 P400",
                              "MANUAL_STEPPER STEPPER=rolls ENABLE=1 SET_POSITION=0", *air))
        if not pump:
            self._quiet()

    def rest(self) -> None:
        self._wait(self._play("SET_PIN PIN=valve VALUE=0", "SET_PIN PIN=pump VALUE=0", "G4 P200",
                              "SET_SERVO SERVO=lever WIDTH=0", "MANUAL_STEPPER STEPPER=rolls ENABLE=0"))
        self._quiet()

    def pick(self, held: bool) -> Pass:
        t = self.t
        lines = [self._rolls(t.push, t.fast)] if held else []
        lines += [
            "SET_PIN PIN=valve VALUE=1", self._lever("lever_down"), f"G4 P{t.down * 1000:.0f}",
            f"G4 P{t.grip * 1000:.0f}", self._lever("lever_up"), f"G4 P{t.up * 1000:.0f}",
            self._rolls(t.pull, t.slow, wait=False), f"G4 P{t.vent * 1000:.0f}", "SET_PIN PIN=valve VALUE=0",
            f"G4 P{max(0.0, t.pull / t.slow - t.vent) * 1000 + 50:.0f}",
        ]
        begin = self._now()
        seen: dict[str, float] = {}
        pile_ok = False

        def look(now: float) -> None:
            nonlocal pile_ok
            pile_ok = pile_ok or self.pile()
            if held and "left" not in seen:
                if not self.held():
                    seen["left"] = now
                elif now - begin > 1.5:
                    self.halt()
                    raise Fault("A card didn't leave the rollers. Pull the plug before you reach in.")
            elif "ready" not in seen and self.held():
                seen["ready"] = now

        self._wait(self._play(*lines), look)
        now = self._now()
        if not self.held():
            return Pass(None, seen["left"] - begin if "left" in seen else None, pile_ok)
        return Pass(seen.get("ready", now) - seen.get("left", begin),
                    seen["left"] - begin if "left" in seen else None, pile_ok)

    def clear(self) -> None:
        self._wait(self._play(self._rolls(self.t.push, self.t.fast)))
        self._quiet()
        if self.held():
            raise Fault("A card didn't leave the rollers. Pull the plug before you reach in.")

    def turn(self, distance: float) -> None:
        self._wait(self._play(self._rolls(distance, self.t.slow)))
        self._quiet()

    def rise(self) -> float:
        # One roller turn and a bit, so that a roller that isn't quite round averages out.
        found: list[float] = []
        self._wait(self._play(self._rolls(38, 60)), lambda now: found.append(self._volts.read()))
        self._quiet()
        # The first quarter second is Klipper getting going, with the rollers still at rest.
        return statistics.fmean(found[len(found) // 4:])


class Feeder:
    def __init__(self, desk: Desk, rig: FeederRig) -> None:
        self.desk, self.rig = desk, rig

    def teach(self) -> None:
        self.desk.say("Down: the cup just touches a full pile. Up: the card's edge is between the rollers.")
        teach(self.desk, self.rig.move, {"d": "lever_down", "u": "lever_up"})
        self.rig.move(self.desk.saved()["lever_up"])

    def roll(self, minutes: float = 1.0) -> None:
        """Rollers only, for the scuff test."""
        self.desk.ask("Rollers only. Feed each card in by hand at the back. Enter to start.")
        self.rig.start(pump=False)
        try:
            for _ in range(round(minutes * 60)):
                self.rig.turn(150)
        finally:
            self.rig.rest()

    def picks(self, count: int = 500) -> bool:
        ready: list[float] = []
        leave: list[float] = []
        tries = misses = doubles = counted = in_box = stops = 0
        in_row = 0
        held = False
        self.desk.ask("Load the pile, wedge in until the top card is at the lip, box in front. Enter to start.")
        self.rig.start()
        try:
            while tries < count:
                got = self.rig.pick(held)
                tries += 1
                self.desk.log("picks", number=tries, ready=got.ready, left=got.left, pile_ok=got.pile_ok)
                in_box += held
                if got.left is not None:
                    leave.append(got.left)
                held = got.ready is not None
                if held:
                    ready.append(got.ready)
                    in_row = 0
                else:
                    misses, in_row = misses + 1, in_row + 1
                if not got.pile_ok:
                    self.desk.say(f"\a{tries}: the pile is low. Push the wedge in a little.")
                if in_row == 3 or tries == count:
                    if held:
                        self.rig.clear()
                        in_box, held = in_box + 1, False
                    self.rig.rest()
                    if in_row == 3:
                        # An empty pile looks just like a bad cup. Only a person can say which it was.
                        if self.desk.ask("Three misses in a row. Was the pile empty? Enter = yes, n = no:") != "n":
                            misses, tries = misses - 3, tries - 3
                        else:
                            stops += 1
                        in_row = 0
                    cards = self.desk.number(f"I counted {in_box} cards. Count the box (Enter to skip):")
                    if cards is not None:
                        doubles, counted = doubles + max(0, cards - in_box), counted + in_box
                        if cards < in_box:
                            self.desk.say("Fewer than I counted. The sensor may see things that aren't there.")
                        self.desk.log("boxes", program=in_box, person=cards)
                    in_box = 0
                    if tries < count:
                        self.desk.ask("Empty the box, pull the wedge out, load again. Enter to go on.")
                        self.rig.start()
        except (Stop, KeyboardInterrupt):
            self.desk.say("Stopped early.")
            self.rig.rest()
        return self._say_picks(ready, leave, tries, misses, doubles, counted, stops, count)

    def _say_picks(self, ready, leave, tries, misses, doubles, counted, stops, count) -> bool:
        if not ready:
            return self.desk.verdict(False, "no card was picked up")
        say, mean = self.desk.verdict, statistics.fmean(ready)
        slow = sorted(ready)[int(0.95 * (len(ready) - 1))]
        good = say(tries >= count, f"{tries} of {count} picks done")
        good &= say(mean <= READY, f"card ready after {mean:.2f} s on average, 95 of 100 within {slow:.2f} s "
                                   f"(wanted {READY})")
        if leave:
            # The first part of this is the motor board getting going, as it will be in the machine too.
            out = statistics.fmean(leave)
            good &= say(out <= LEAVE, f"card gone after {out:.2f} s (the speed estimate used {LEAVE})")
            self.desk.say(f"      whole round {mean + out:.2f} s")
        good &= say(misses <= MISS_SHARE * tries, f"{misses} misses in {tries} (at most {MISS_SHARE:.0%})")
        if counted:
            good &= say(doubles <= DOUBLE_SHARE * counted, f"{doubles} extra cards in {counted} counted "
                                                          f"(at most {DOUBLE_SHARE:.1%})")
        else:
            good = say(False, "doubles unknown, because nobody counted the box")
        self.desk.say(f"      {stops} stops that needed a hand")
        self.desk.log("summary", ready=round(mean, 3), slowest_5_percent=round(slow, 3),
                      leave=round(statistics.fmean(leave), 3) if leave else None, picks=tries, misses=misses,
                      doubles=doubles if counted else None, counted=counted, stops=stops)
        return good

    def doubles(self, pairs: int = 50, singles: int = 200) -> bool:
        """Can the sensor tell two cards from one? Learns on the first half and is marked on the second."""
        kind = self.desk.ask("What are you testing (raw, sleeved, toploader)?")
        readings: dict[int, list[float]] = {1: [], 2: []}
        wanted = {1: singles, 2: pairs}
        self.rig.start(pump=False)
        try:
            # In small turns, so that slow drift can't pass for a difference.
            rounds = 10
            for turn in range(rounds):
                for cards, total in wanted.items():
                    for _ in range(total * (turn + 1) // rounds - total * turn // rounds):
                        self.desk.ask(f"Hold {'ONE card' if cards == 1 else 'TWO cards together'} "
                                      f"to the rollers, then Enter.")
                        self.rig.turn(30)
                        volts = self.rig.rise()
                        self.rig.clear()
                        readings[cards].append(volts)
                        self.desk.log("doubles", kind=kind, cards=cards, volts=round(volts, 5))
        except (Stop, KeyboardInterrupt):
            self.desk.say("Stopped early.")
        finally:
            self.rig.rest()
        return self.judge(kind, readings[1], readings[2])

    def judge(self, kind: str, one: list[float], two: list[float]) -> bool:
        if min(len(one), len(two)) < 10:
            return self.desk.verdict(False, "too few cards to say anything")
        learn_1, mark_1 = one[::2], one[1::2]
        learn_2, mark_2 = two[::2], two[1::2]
        middle_1, middle_2 = statistics.median(learn_1), statistics.median(learn_2)
        line, up = (middle_1 + middle_2) / 2, middle_2 > middle_1
        caught = sum((v > line) is up for v in mark_2)
        false = sum((v > line) is up for v in mark_1)
        self.desk.log("doubles-summary", kind=kind, line=round(line, 5), caught=caught, of=len(mark_2),
                      false_alarms=false, singles=len(mark_1))
        good = self.desk.verdict(caught >= CAUGHT_SHARE * len(mark_2), f"{kind}: caught {caught} of {len(mark_2)} "
                                                                     f"doubles (wanted {CAUGHT_SHARE:.0%})")
        return good & self.desk.verdict(false <= FALSE_SHARE * len(mark_1),
                                        f"{kind}: {false} false alarms in {len(mark_1)} single cards "
                                        f"(at most {FALSE_SHARE:.0%})")


# ---- Pretend hardware ----


class PretendTray:
    def __init__(self, seed: int = 1, full_at: int = 12) -> None:
        self.moves: list[int] = []
        self.is_limp, self._time, self._full_at = True, 0.0, full_at

    def move(self, pulse: int) -> None:
        self.moves.append(pulse)
        self.is_limp = False

    def limp(self) -> None:
        self.is_limp = True

    def covered(self) -> bool:
        return len(self.moves) // 2 >= self._full_at

    def now(self) -> float:
        return self._time

    def sleep(self, seconds: float) -> None:
        self._time += seconds


class PretendFeeder:
    def __init__(self, seed: int = 1, pile: int = 100, miss: float = 0.03, ready: float = 1.1,
                 apart: float = 0.1) -> None:
        self._rng, self._pile, self._left = random.Random(seed), pile, pile
        self._miss, self._ready, self._apart = miss, ready, apart
        self.on, self._cards, self._turns = False, 1, 0

    def move(self, pulse: int) -> None:
        pass

    def start(self, pump: bool = True) -> None:
        self.on, self._left = True, self._pile

    def rest(self) -> None:
        self.on = False

    def pick(self, held: bool) -> Pass:
        left = self._rng.gauss(0.24, 0.01) if held else None
        if not self._left or self._rng.random() < self._miss:
            return Pass(None, left, bool(self._left))
        self._left -= 1
        return Pass(self._rng.gauss(self._ready, 0.05), left, self._left % 10 != 0)

    def clear(self) -> None:
        pass

    def held(self) -> bool:
        return False

    def pile(self) -> bool:
        return bool(self._left)

    def turn(self, distance: float) -> None:
        pass

    def rise(self) -> float:
        # Same order as the test: twenty single cards, then five pairs.
        cards = 1 if self._turns % 25 < 20 else 2
        self._turns += 1
        return 1.65 + self._apart * cards + self._rng.gauss(0, 0.01)


ORDERS = {
    "tray-teach": "find the servo's rest and open positions (do this first)",
    "tray-open": "open the empty tray 200 times",
    "tray-drop": "drop cards for the slow-motion film and the landing test",
    "tray-fill": "fill the bin until the sensor says full",
    "tray-empty": "see whether the sensor can tell an empty tray from a card",
    "feeder-teach": "find the lever's up and down positions (do this first)",
    "feeder-eyes": "show what the sensors see",
    "feeder-roll": "turn the rollers only, for the scuff test",
    "feeder-picks": "time 500 picks, and count misses and doubles",
    "feeder-doubles": "test the double-card sensor",
}


def main(words: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m cardsorter.bench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {name:16}{text}" for name, text in ORDERS.items()))
    parser.add_argument("order", choices=list(ORDERS), metavar="order")
    parser.add_argument("--times", type=int, help="how many, if not the usual number")
    parser.add_argument("--pretend", action="store_true", help="no hardware: made-up cards and sensors")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=NUMBER",
                        help=f"change a feeder time, such as up=0.4. Names: {', '.join(Times.__annotations__)}")
    args = parser.parse_args(words)
    try:
        times = Times(**{name: float(value) for name, value in (s.split("=", 1) for s in args.set)})
    except (TypeError, ValueError):
        parser.error("--set needs a name from the list and a number, such as --set up=0.4")
    if args.times is not None and args.times < 1:
        parser.error("--times has to be 1 or more")
    if min(vars(times).values()) <= 0 or max(times.slow, times.fast) > 400:
        parser.error("times and speeds have to be above 0, and speeds 400 at most")
    # Made-up results must never mix with real ones.
    desk = Desk(FOLDER / "pretend" if args.pretend else FOLDER)
    if args.pretend:
        desk.say("PRETEND: made-up results, nothing moves.")
    many = (args.times,) if args.times and not args.order.endswith("-teach") else ()
    try:
        if args.order.startswith("tray"):
            tray = Tray(desk, PretendTray() if args.pretend else PiTray())
            if args.pretend and args.order != "tray-teach":
                desk.save(tray_rest=1500, tray_open=1900)
            {"tray-teach": tray.teach, "tray-open": tray.open_many, "tray-drop": tray.drop,
             "tray-fill": tray.fill, "tray-empty": tray.empty_check}[args.order](*many)
        else:
            if args.pretend:
                rig: FeederRig = PretendFeeder()
            else:
                volts = None
                if args.order == "feeder-doubles":
                    from cardsorter.pi import I2C, Volts

                    volts = Volts(I2C())
                rig = KlipperFeeder(desk.saved(), times, volts=volts)
            feeder = Feeder(desk, rig)
            if args.order == "feeder-eyes":
                while True:
                    desk.ask(f"card at the rollers: {rig.held()}   pile: {rig.pile()}   Enter = again, q = stop")
            {"feeder-teach": feeder.teach, "feeder-roll": feeder.roll, "feeder-picks": feeder.picks,
             "feeder-doubles": feeder.doubles}[args.order](*many)
    except (Stop, KeyboardInterrupt):
        desk.say("Stopped.")
    except Fault as fault:
        desk.say(f"STOPPED: {fault}")
    desk.say(f"Results are in {desk.folder}")


if __name__ == "__main__":
    main()
