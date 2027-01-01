"""The bench test programs, with pretend hardware and a pretend motor board."""

import csv
import re
import threading
from pathlib import Path

import pytest

from cardsorter import bench
from cardsorter.bench import Desk, Feeder, KlipperFeeder, PretendFeeder, PretendTray, Times, Tray
from cardsorter.hardware import Fault
from cardsorter.pi import Servos, Volts

CONFIG = (Path(__file__).parents[1] / "klipper" / "bench.cfg").read_text()


def desk(tmp_path, answer=lambda question: ""):
    said = []
    d = Desk(tmp_path, ask=answer, say=lambda *words: said.append(" ".join(map(str, words))))
    d.said = said
    return d


def rows(tmp_path, name):
    with (tmp_path / f"{name}.csv").open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


class FakeBus:
    def __init__(self, answer=b"\0\0"):
        self.sent, self.answer = [], answer

    def write(self, address, data):
        self.sent.append((address, bytes(data)))

    def read(self, address, count):
        return self.answer


def test_servo_board_gets_the_right_numbers():
    bus = FakeBus()
    servos = Servos(bus)
    assert (0x40, bytes([0xFE, 121])) in bus.sent  # 25 MHz / 4096 / 50 - 1
    servos.go(2, 1500)
    assert bus.sent[-1] == (0x40, bytes([0x0E, 0, 0, 307 & 0xFF, 307 >> 8]))  # 1.5 of 20 ms, out of 4096
    servos.off(2)
    assert bus.sent[-1] == (0x40, bytes([0x0E, 0, 0, 0, 0x10]))


@pytest.mark.parametrize("pulse", [0, 599, 2401, 15000])
def test_servo_is_never_sent_past_its_ends(pulse):
    with pytest.raises(ValueError):
        Servos(FakeBus()).go(0, pulse)


def test_input_board_reads_volts():
    bus = FakeBus((16384).to_bytes(2, "big"))
    assert Volts(bus).read() == pytest.approx(2.048)
    assert bus.sent[0] == (0x48, bytes([0x01, 0xC3, 0xE3]))
    assert Volts(FakeBus((-8).to_bytes(2, "big", signed=True))).read() == pytest.approx(-0.001)


def test_teaching_saves_both_positions_and_lets_go(tmp_path):
    answers = iter(["", "r", "++", "+", "o"])
    d, rig = desk(tmp_path, lambda q: next(answers)), PretendTray()
    Tray(d, rig).teach()
    assert d.saved() == {"tray_rest": 1500, "tray_open": 1560}
    assert rig.is_limp


def test_teaching_stops_at_the_servos_ends(tmp_path):
    answers = iter([""] + ["--"] * 40 + ["r", "o"])
    rig = PretendTray()
    Tray(desk(tmp_path, lambda q: next(answers)), rig).teach()
    assert min(rig.moves) == 600


def ready_tray(tmp_path, answer, **kw):
    d = desk(tmp_path, answer)
    d.save(tray_rest=1500, tray_open=1900)
    rig = PretendTray(**kw)
    return d, rig, Tray(d, rig)


def test_opening_passes_only_if_every_one_opened(tmp_path):
    d, rig, tray = ready_tray(tmp_path, lambda q: "")
    assert tray.open_many(10) is True
    assert rig.moves == [1900, 1500] * 10 and rig.is_limp
    assert len(rows(tmp_path, "tray-open")) == 10
    once = iter(["", "n"] + [""] * 18)
    d, rig, tray = ready_tray(tmp_path, lambda q: next(once))
    assert tray.open_many(10) is False


def test_stopping_early_is_not_a_pass(tmp_path):
    answers = iter(["", "", "q"])
    _, _, tray = ready_tray(tmp_path, lambda q: next(answers))
    assert tray.open_many(10) is False


def test_an_untaught_tray_does_not_move(tmp_path):
    rig = PretendTray()
    with pytest.raises(Fault):
        Tray(desk(tmp_path), rig).push()
    assert not rig.moves


def test_servo_goes_limp_even_if_something_breaks(tmp_path):
    _, rig, tray = ready_tray(tmp_path, lambda q: "")
    rig.sleep = lambda s: (_ for _ in ()).throw(KeyboardInterrupt)
    with pytest.raises(KeyboardInterrupt):
        tray.push()
    assert rig.is_limp


@pytest.mark.parametrize("frames,word", [("84", "PASS"), ("85", "PASS"), ("108", "PASS"), ("109", "FAIL")])
def test_film_frames(tmp_path, frames, word):
    d, _, tray = ready_tray(tmp_path, lambda q: frames if "frames" in q else "raw")
    tray.drop(1)
    assert d.said[-1].startswith(word)
    assert ("full speed" in d.said[-1]) is (int(frames) <= 84)


def test_bin_is_full_only_when_the_sensor_stays_covered(tmp_path):
    d, rig, tray = ready_tray(tmp_path, lambda q: "raw", full_at=7)
    steady, looks = rig.covered, iter(range(10**6))
    rig.covered = lambda: steady() or next(looks) % 10 < 3  # falling cards flash past
    tray.fill()
    assert rows(tmp_path, "bin-full")[0]["cards"] == "7"


def test_empty_tray_sensor_counts_both_kinds_of_mistake(tmp_path):
    d, rig, tray = ready_tray(tmp_path, lambda q: "")
    rig.covered = lambda: False  # blind: right about empty trays, wrong about every card
    assert tray.empty_check(2) is False
    assert "8 wrong of 10" in d.said[-1]


# ---- feeder ----


def counting(tmp_path, extra=0):
    """A person who counts the box right, plus `extra` cards that came along unseen."""
    left = [extra]

    def answer(question):
        found = re.search(r"I counted (\d+)", question)
        if found:
            now, left[0] = left[0], 0
            return str(int(found[1]) + now)
        return ""

    return desk(tmp_path, answer)


def test_good_picks_pass(tmp_path):
    d, rig = counting(tmp_path), PretendFeeder()
    assert Feeder(d, rig).picks(500) is True
    assert not rig.on
    summary = rows(tmp_path, "summary")[0]
    assert summary["picks"] == "500" and summary["doubles"] == "0"
    assert float(summary["ready"]) == pytest.approx(1.1, abs=0.02)


def test_an_empty_pile_is_not_counted_as_misses(tmp_path):
    d = counting(tmp_path)
    Feeder(d, PretendFeeder(miss=0)).picks(250)
    assert rows(tmp_path, "summary")[0]["misses"] == "0"
    boxes = rows(tmp_path, "boxes")
    assert sum(int(b["program"]) for b in boxes) == 250


@pytest.mark.parametrize("change,reason", [
    (dict(ready=1.45), "card ready after"), (dict(miss=0.12), "misses in"), (dict(extra=3), "extra cards"),
])
def test_bad_picks_fail_for_the_right_reason(tmp_path, change, reason):
    d = counting(tmp_path, change.pop("extra", 0))
    assert Feeder(d, PretendFeeder(**change)).picks(500) is False
    failed = [line for line in d.said if line.startswith("FAIL")]
    assert len(failed) == 1 and reason in failed[0]


def test_uncounted_boxes_never_pass(tmp_path):
    d = desk(tmp_path)
    assert Feeder(d, PretendFeeder()).picks(200) is False
    assert any("nobody counted" in line for line in d.said)


def test_stopping_picks_early_turns_the_pump_off(tmp_path):
    rig = PretendFeeder()
    real, n = rig.pick, iter(range(100))
    rig.pick = lambda held: real(held) if next(n) < 20 else (_ for _ in ()).throw(KeyboardInterrupt)
    assert Feeder(counting(tmp_path), rig).picks(500) is False
    assert not rig.on


def test_double_sensor_passes_when_it_can_tell_and_fails_when_it_cannot(tmp_path):
    assert Feeder(desk(tmp_path, lambda q: "raw"), PretendFeeder(apart=0.1)).doubles() is True
    assert Feeder(desk(tmp_path, lambda q: "raw"), PretendFeeder(apart=0.0)).doubles() is False
    assert Feeder(desk(tmp_path, lambda q: "raw"), PretendFeeder(apart=-0.1)).doubles() is True  # magnet turned over


# ---- the motor board ----


class Board:
    """Plays a script on its own clock and moves one pretend card."""

    def __init__(self, sticks=False, misses=False, error=None):
        self.time, self.scripts, self.asked = 0.0, [], []
        self.card, self.sticks, self.misses, self.error = False, sticks, misses, error
        self.events = []

    def run(self, script):
        self.scripts.append(script)
        at, rolls = self.time + 0.25, 0.0  # Klipper's start from rest
        for line in script.split("\n"):
            if line.startswith("G4"):
                at += float(line.split("P")[1]) / 1000
            elif line.startswith("MANUAL_STEPPER") and "MOVE" in line:
                speed = float(re.search(r"SPEED=(\d+)", line)[1])
                move = float(re.search(r"MOVE=([\d.]+)", line)[1])
                took = (move - getattr(self, "at", 0.0)) / speed
                self.at = move
                if "SYNC=0" in line:
                    if not self.misses:
                        self.events.append((at + took * 0.8, True))
                else:
                    if self.card and not self.sticks:
                        self.events.append((at + took * 0.85, False))
                    at += took
        reply = type("Reply", (), {})()
        reply.done, reply.error, reply.ends = threading.Event(), self.error, at
        self.reply = reply
        if "deadman DURATION=0" in script or self.error:
            reply.done.set()
        return reply

    def ask(self, method, **params):
        self.asked.append(method)

    def sleep(self, seconds):
        self.time += seconds
        for event in [e for e in self.events if e[0] <= self.time]:
            self.card = event[1]
            self.events.remove(event)
        if self.time >= self.reply.ends:
            self.reply.done.set()


PLACES = {"lever_up": 1900, "lever_down": 1100}


def feeder(board, **kw):
    return KlipperFeeder(PLACES, link=board, held=lambda: board.card, pile=lambda: True,
                         clock=lambda: board.time, sleep=board.sleep, **kw)


def test_a_pick_is_one_script_in_the_right_order():
    board = Board()
    rig = feeder(board)
    got = rig.pick(False)
    (script,) = board.scripts
    order = [script.index(w) for w in ("deadman DURATION=15", "valve VALUE=1", "WIDTH=0.001100", "WIDTH=0.001900",
                                       "STEPPER=rolls", "valve VALUE=0", "M400")]
    assert order == sorted(order)
    assert got.left is None and 0.9 < got.ready < 1.3


def test_time_runs_from_the_moment_the_last_card_has_left():
    board = Board()
    rig = feeder(board)
    rig.pick(False)
    got = rig.pick(True)
    # 0.25 s from rest, then 85% of 110 mm at 350 mm/s.
    assert got.left == pytest.approx(0.25 + 0.85 * 110 / 350, abs=0.01)
    t = Times()
    assert got.ready == pytest.approx(0.15 * 110 / 350 + t.down + t.grip + t.up + 0.8 * t.pull / t.slow, abs=0.01)


def test_a_miss_is_a_miss():
    assert feeder(Board(misses=True)).pick(False).ready is None


def test_a_stuck_card_stops_everything():
    board = Board()
    rig = feeder(board)
    rig.pick(False)
    board.sticks = True
    with pytest.raises(Fault, match="didn't leave"):
        rig.pick(True)
    assert board.asked == ["emergency_stop"]


def test_a_refused_move_and_an_untaught_lever_stop_it():
    with pytest.raises(Fault, match="refused"):
        feeder(Board(error="refused")).pick(False)
    with pytest.raises(Fault, match="feeder-teach"):
        KlipperFeeder({}, link=Board(), held=bool, pile=bool).pick(False)


def test_the_safety_timer_is_off_whenever_a_person_may_be_thinking():
    board = Board()
    rig = feeder(board, volts=type("V", (), {"read": lambda self: 1.0})())
    for step in (lambda: rig.start(pump=False), lambda: rig.turn(30), rig.rise, rig.clear, rig.rest, lambda: rig.move(1500)):
        step()
        assert board.scripts[-1].endswith("deadman DURATION=0")
    assert "PIN=pump VALUE=1" not in "\n".join(board.scripts)
    rig.start()
    rig.pick(False)  # between picks nobody is asked anything, so it stays on
    assert "DURATION=15" in board.scripts[-1]


def test_config_has_everything_the_program_uses():
    board = Board()
    rig = feeder(board)
    rig.start()
    rig.pick(False)
    rig.rest()
    text = "\n".join(board.scripts)
    for kind, names in {"manual_stepper": r"STEPPER=(\w+)", "servo": r"SERVO=(\w+)", "output_pin": r"PIN=(\w+)",
                        "delayed_gcode": r"ID=(\w+)"}.items():
        found = {n for n in re.findall(names, text)}
        assert found
        for name in found:
            assert f"[{kind} {name}]" in CONFIG
    pins = re.findall(r"^\w*pin: [!^~]*(gpio\d+)", CONFIG, re.M)
    assert len(pins) == len(set(pins))
    # Pump and valve must go off when the board stops.
    assert CONFIG.count("shutdown_value: 0") == 2
    assert text.rstrip().endswith("deadman DURATION=0")


def test_every_order_runs_with_pretend_hardware(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bench, "FOLDER", tmp_path)
    monkeypatch.setattr(Desk, "ask", lambda self, q: "r" if "save as" in q and not self.saved() else
                        "o" if "o = save" in q else "d" if "d = save" in q and "lever_down" not in self.saved() else
                        "u" if "u = save" in q else "")
    monkeypatch.setattr(PretendTray, "sleep", lambda self, s: None)
    for order in bench.ORDERS:
        if order in ("feeder-eyes", "tray-drop"):
            continue
        bench.main([order, "--pretend", "--times", "20"])
    out = capsys.readouterr().out
    assert "PRETEND" in out and "STOPPED" not in out
    assert not (tmp_path / "summary.csv").exists()  # made-up results stay in their own folder


@pytest.mark.parametrize("bad", ["up", "up=x", "nose=1", "up=-1", "fast=900"])
def test_bad_settings_are_refused(bad):
    with pytest.raises(SystemExit):
        bench.main(["feeder-picks", "--pretend", "--set", bad])
