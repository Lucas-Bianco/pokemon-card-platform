"""What goes out to Klipper and to the app, and how their answers are read."""

import json
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from cardsorter.brain import AppBrain, read_answer
from cardsorter.hardware import Fault
from cardsorter.klipper import END, KlipperArm, KlipperBelt, Link
from cardsorter.settings import CHECK_ME

CONFIGS = Path(__file__).parents[1] / "klipper"


class FakeKlipper:
    def __init__(self):
        self.near, self._far = socket.socketpair()
        self.state, self.power = "ready", "PRESSED"
        self.scripts, self.methods, self.errors, self.mute = [], [], {}, False
        self.height = 55.3
        threading.Thread(target=self._serve, daemon=True).start()

    def _status(self):
        return {
            "webhooks": {"state": self.state, "state_message": "Lost 12 V\nmore"},
            "gcode_button power": {"state": self.power},
            "toolhead": {"position": [0, 0, self.height, 0]},
        }

    def tell(self):
        self._far.sendall(json.dumps({"params": {"status": self._status()}}).encode() + END)

    def _receive(self):
        try:
            return self._far.recv(65536)
        except OSError:
            return b""

    def _serve(self):
        left = b""
        while data := self._receive():
            *whole, left = (left + data).split(END)
            for part in whole:
                message = json.loads(part)
                self.methods.append(message["method"])
                script = message["params"].get("script", "")
                self.scripts.append(script)
                if self.mute:
                    continue
                if message["method"] == "gcode/firmware_restart":
                    self.state = "ready"
                reply = {"id": message["id"], "result": {"status": self._status()}}
                for word, error in self.errors.items():
                    if word in script:
                        reply = {"id": message["id"], "error": {"message": error}}
                self._far.sendall(json.dumps(reply).encode() + END)


class Sensors:
    def pressure(self):
        return 0.0

    def weight(self):
        return 10.0

    def nip(self):
        return 0.0

    def pile(self):
        return 0.0

    def photo(self):
        return b""


class FakePushers:
    def __init__(self):
        self.did = []

    def go(self, bay, side):
        self.did.append((bay, side))

    def off(self):
        self.did.append("off")


def finish(hw, limit=4.0):
    end = time.monotonic() + limit
    while hw.busy():
        assert time.monotonic() < end, "never finished"
        time.sleep(0.005)


def wait_for(check, limit=2):
    end = time.monotonic() + limit
    while not check():
        assert time.monotonic() < end, "never happened"
        time.sleep(0.005)


def test_arm_homes_up_before_it_turns():
    far = FakeKlipper()
    hw = KlipperArm(Link(far.near), Sensors())
    hw.start_home()
    finish(hw)
    home = next(s for s in far.scripts if "G28" in s)
    assert home.index("G28 Z") < home.index("G28 X")


def test_arm_move_and_feel():
    far = FakeKlipper()
    hw = KlipperArm(Link(far.near), Sensors())
    hw.start_home()
    finish(hw)
    hw.start_move(swing=-180.0)
    finish(hw)
    assert any("G1 X-180.000 F9000" in s for s in far.scripts)
    hw.start_feel()
    finish(hw)
    assert hw.felt() == 55.3
    with pytest.raises(Fault, match="while it was down"):
        hw.start_move(swing=0.0)


def test_touching_nothing_is_an_answer_but_any_other_error_is_a_fault():
    far = FakeKlipper()
    hw = KlipperArm(Link(far.near), Sensors())
    far.errors["PROBE_SPEED"] = "No trigger on probe after full movement"
    hw.start_feel()
    finish(hw)
    assert hw.felt() is None
    far.errors["PROBE_SPEED"] = "Probe triggered prior to movement"
    hw.start_feel()
    with pytest.raises(Fault, match="prior to movement"):
        finish(hw)


def test_a_shut_down_board_is_a_fault_and_homing_restarts_it():
    far = FakeKlipper()
    hw = KlipperArm(Link(far.near), Sensors())
    far.state = "shutdown"
    far.tell()
    wait_for(lambda: hw._state() == "shutdown")
    with pytest.raises(Fault, match="Lost 12 V"):
        hw.alive()
    hw.start_home()
    finish(hw)
    assert far.methods.count("gcode/firmware_restart") == 1
    assert any("G28 Z" in s for s in far.scripts)


def test_a_long_move_gets_more_time_than_the_heartbeat():
    far = FakeKlipper()
    hw = KlipperBelt(Link(far.near), Sensors(), FakePushers())
    hw.start_belt(820.0)
    finish(hw)
    move = next(s for s in far.scripts if "STEPPER=belt" in s)
    assert move.startswith("UPDATE_DELAYED_GCODE ID=deadman DURATION=15")
    assert move.endswith("M400\nHEARTBEAT")
    assert hw._s.move_time_limit < 15


def test_power_loss_is_seen():
    far = FakeKlipper()
    hw = KlipperArm(Link(far.near), Sensors())
    wait_for(hw.power)
    far.power = "RELEASED"
    far.tell()
    wait_for(lambda: not hw.power())


def test_a_silent_or_broken_link_is_a_fault():
    far = FakeKlipper()
    clock = [0.0]
    hw = KlipperArm(Link(far.near), Sensors())
    hw._clock = lambda: clock[0]
    far.mute = True
    clock[0] = 10.0
    hw.alive()
    clock[0] = 13.0
    with pytest.raises(Fault, match="doesn't answer"):
        hw.alive()
    far._far.shutdown(socket.SHUT_RDWR)
    wait_for(lambda: hw._link.closed)
    with pytest.raises(Fault, match="broke"):
        hw.alive()


def test_halt_is_an_emergency_stop_and_lets_go_of_the_pushers():
    far = FakeKlipper()
    pushers = FakePushers()
    hw = KlipperBelt(Link(far.near), Sensors(), pushers)
    hw.start_belt(100.0)
    hw.start_belt(50.0)
    finish(hw)
    assert any("STEPPER=belt MOVE=150.000 SPEED=150" in s for s in far.scripts)
    hw.halt("test")
    wait_for(lambda: "emergency_stop" in far.methods)
    assert pushers.did == ["off"]


@pytest.mark.parametrize("name, side", [("arm", KlipperArm), ("belt", KlipperBelt)])
def test_the_config_has_everything_the_program_uses(name, side):
    config = "".join((CONFIGS / f).read_text(encoding="utf-8") for f in ("common.cfg", f"{name}.cfg"))
    for section in ("[gcode_macro HEARTBEAT]", "[delayed_gcode deadman]", "[gcode_button power]"):
        assert section in config
    # High means the 12 V is on, so an inverted pin would miss a power cut.
    assert re.search(r"^pin: ~gpio16$", config, re.M)
    for pin in re.findall(r"PIN=(\w+)", side.HOME + side.REST):
        assert f"[output_pin {pin}]" in config
    for stepper in re.findall(r"STEPPER=(\w+)", side.HOME + side.REST):
        assert f"[manual_stepper {stepper}]" in config
    pins = [
        re.sub(r"[\^!~]", "", pin)
        for pin in re.findall(r"^(?:step|dir|enable|endstop|diag)?_?pin: *(\S+)", config, re.M)
        if "virtual" not in pin
    ]
    assert len(pins) == len(set(pins)), "a pin is used twice"


# -- the card app -------------------------------------------------------------


@pytest.mark.parametrize("status, body, number", [
    (200, b'{"bin": 3, "reason": null, "card": {"name": "Pikachu"}}', 3),
    (200, b'{"bin": 0, "reason": "Not sure", "card": null}', CHECK_ME),
    (200, b'{"bin": 9}', CHECK_ME),
    (200, b'{"bin": -1}', CHECK_ME),
    (200, b'{"bin": true}', CHECK_ME),
    (200, b'{"bin": "3"}', CHECK_ME),
    (200, b"[]", CHECK_ME),
    (200, b"<html>", CHECK_ME),
    (204, b"", CHECK_ME),
])
def test_anything_odd_from_the_app_is_check_me(status, body, number):
    said = read_answer(status, body, bins=5)
    assert said.bin == number and said.empty == (status == 204)


def test_app_gets_the_photo_and_a_dead_app_is_lost():
    got = {}

    class App(BaseHTTPRequestHandler):
        def do_POST(self):
            got.update(path=self.path, body=self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"bin": 2}')

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), App)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    brain = AppBrain(f"http://127.0.0.1:{server.server_port}/", 7, bins=5)
    question = brain.ask(b"\xff\xd8photo")
    wait_for(question.answer)
    assert question.answer().bin == 2
    assert got["path"] == f"/sorter/runs/7/cards?photo_id={question.photo_id}&skip_empty=true"
    assert b"\xff\xd8photo" in got["body"] and b'name="file"' in got["body"]
    server.shutdown()
    server.server_close()
    question = brain.ask(b"photo")
    wait_for(question.lost, limit=8)  # Windows takes 2 s to refuse a connection.
    assert question.answer() is None


def test_a_slow_app_is_not_a_lost_one():
    class Slow(BaseHTTPRequestHandler):
        def do_POST(self):
            time.sleep(0.8)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    question = AppBrain(f"http://127.0.0.1:{server.server_port}", 1, 5, timeout=0.2).ask(b"photo")
    time.sleep(0.6)
    assert not question.lost() and question.answer() is None
    server.shutdown()
    server.server_close()
