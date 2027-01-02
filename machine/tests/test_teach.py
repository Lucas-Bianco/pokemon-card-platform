"""Showing the cameras empty trays and card backs, on a pretend ring whose cameras give drawn pictures."""

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace

import numpy as np
import pytest

from cardsorter.control import Control, State
from cardsorter.drawn import Pictured, back, card
from cardsorter.looking import EyeBrain
from cardsorter.machine import Machine, Refused
from cardsorter.ring import RingSorter
from cardsorter.screen import serve
from cardsorter.settings import CHECK_ME, RingSettings
from cardsorter.sim import SimCard, SimRing
from cardsorter.teach import BACK, TRAYS, Lesson, Taught

#: Few pixels, to be quick.
PER_MM = 5.0
TWO = RingSettings(feeders=(0, 10))


class PictureRing(Pictured, SimRing):
    per_mm = PER_MM


def ring_with(*piles, settings=TWO, faces=None):
    ring = PictureRing([[SimCard(n, 0) for n in pile] for pile in piles] or [[], []], settings)
    ring.faces = {"back": (back(), 0.0), "front": (card(1), 180.0)} | (faces or {})
    return ring


def teach(taught, what, ring, settings=TWO):
    control = Control()
    control.resume()
    lesson = Lesson(ring, control, taught, what, settings)
    lesson.run()
    assert ring.harm == []
    return lesson


@pytest.fixture(scope="module")
def shown(tmp_path_factory):
    """A folder in which the trays and one back are known."""
    folder = tmp_path_factory.mktemp("taught")
    taught = Taught(folder, TWO, PER_MM)
    assert teach(taught, TRAYS, ring_with()).control.state is State.FINISHED
    lesson = teach(taught, BACK, ring_with(["back"], []))
    assert lesson.control.state is State.FINISHED, lesson.control.reason
    assert not taught.measured
    lesson.keep()
    return folder


@pytest.fixture
def known(shown, tmp_path):
    """A copy of it that a test may change."""
    for file in shown.iterdir():
        (tmp_path / file.name).write_bytes(file.read_bytes())
    return Taught(tmp_path, TWO, PER_MM)


def test_every_camera_learns_every_tray_by_its_number(known):
    assert known.trays_done and known.trays_at
    for eye in known.eyes:
        # Each pretend tray has its own shade, which goes round in fives.
        shades = [eye.empty[n].mean() for n in range(20)]
        assert [round(s - shades[0]) for s in shades] == [n % 5 for n in range(20)]


def test_the_back_rides_past_every_camera_and_ends_in_check_me(known):
    ring = ring_with(["back", "front"], ["front"])
    lesson = teach(known, BACK, ring)
    assert lesson.control.state is State.FINISHED and len(lesson.found) == 2
    assert ring.bins[CHECK_ME] == ["back"] and [len(p) for p in ring.piles] == [1, 1]
    assert not any(ring.trays) and len(known.backs) == 1  # only a person keeps it


def test_after_a_restart_it_sorts_by_which_way_a_card_lies(known):
    faces, cards = {}, []
    for i in range(24):
        way = i % 3
        faces[f"c{i}"] = (back() if way == 2 else card(i), 180.0 if way == 1 else 0.0)
        cards.append(SimCard(f"c{i}", way + 1))
    settings = replace(TWO, answer_time=10 ** 6)
    ring = ring_with(faces=faces)
    ring.piles = [cards[::2], cards[1::2]]
    # As after a run that stopped halfway round: the ring has to find its mark first.
    ring.moved = 7
    tick = ring.sleep
    ring.sleep = lambda seconds: (tick(seconds), time.sleep(0.0005))
    control = Control()
    control.resume()
    RingSorter(ring, EyeBrain(known.eyes), control, ["up", "down", "back"], settings).run()
    assert control.state is State.FINISHED, control.reason
    assert ring.harm == [] and CHECK_ME not in {n for n, x in ring.bins.items() if x}
    assert {n: {int(c[1:]) % 3 + 1 for c in x} for n, x in ring.bins.items() if x and n < 4} == {1: {1}, 2: {2}, 3: {3}}


def test_a_card_left_in_a_tray_is_not_learned_as_an_empty_one(tmp_path):
    taught = Taught(tmp_path, TWO, PER_MM)
    ring = ring_with()
    ring.trays[4], ring.sticky[4] = ["front"], 99
    stopped = teach(taught, TRAYS, ring).control
    assert stopped.state is State.STOPPED and "still holds a card" in stopped.reason
    # The same with a sensor that overlooks it: then the pictures show it.
    ring = ring_with()
    ring.trays[4], ring.sticky[4] = ["front"], 99
    ring.tray_empty = lambda feeder: True
    stopped = teach(taught, TRAYS, ring).control
    assert stopped.state is State.STOPPED and "something in tray 5" in stopped.reason
    assert not taught.trays_done and not list(tmp_path.iterdir())


@pytest.mark.parametrize("lamp, said", [(0.1, "almost nothing"), (3.5, "too much light")])
def test_bad_light_is_noticed_and_the_old_pictures_stay(known, lamp, said):
    before = known.eyes[1].empty[3].copy()
    ring = ring_with()
    ring.lamps = {1: lamp}
    lesson = teach(known, TRAYS, ring)
    assert lesson.control.state is State.STOPPED and "Camera 2" in lesson.control.reason
    assert said in lesson.control.reason and np.array_equal(known.eyes[1].empty[3], before)
    # A person puts it right and presses Resume.
    ring.lamps = {}
    lesson.control.resume()
    lesson.run()
    assert lesson.control.state is State.FINISHED


def test_a_camera_without_a_picture(known):
    ring = ring_with()
    ring.photo_at = lambda camera: b""
    assert "Camera 1 gives no picture" in teach(known, TRAYS, ring).control.reason


def test_a_full_memory_card(known, monkeypatch):
    def full(name, what):
        raise OSError("no space left")

    monkeypatch.setattr(known, "_write", full)
    assert "couldn't be saved" in teach(known, TRAYS, ring_with()).control.reason


def test_what_can_go_wrong_with_a_back(known):
    assert "Feeder 1 is empty" in teach(known, BACK, ring_with([], ["back"])).control.reason

    ring = ring_with(["back", "front"], [])
    ring.piles[0][0].clings = True
    assert "Two cards" in teach(known, BACK, ring).control.reason
    assert ring.bins[CHECK_ME] == ["back", "front"]

    ring = ring_with(["back"], [])
    ring.piles[0][0].slips = 99
    assert "can't pick up" in teach(known, BACK, ring).control.reason

    for color in (200, (20, 40, 150)):
        plain = ring_with(["plain"], [], faces={"plain": (np.full((880, 630, 3), color, np.uint8), 0.0)})
        lesson = teach(known, BACK, plain)
        assert "too plain" in lesson.control.reason and lesson.found == []

    ring = ring_with(["back"], [])
    see = ring.photo_at
    ring.photo_at = lambda camera: see(camera) if camera == 0 else ring_with().photo_at(camera)
    assert "Camera 2 didn't see the card" in teach(known, BACK, ring).control.reason

    ring = ring_with(["back"], [])
    ring.out.add(CHECK_ME)
    assert "Check me is out" in teach(known, BACK, ring).control.reason


def far_off():
    ring = ring_with(["back"], [])
    ring.nearer = {0: 1.08, 1: 0.9}
    return ring


def test_a_raw_card_measures_how_high_each_camera_hangs(tmp_path):
    taught = Taught(tmp_path, TWO, PER_MM)
    teach(taught, TRAYS, far_off())
    since = taught.trays_at
    lesson = teach(taught, BACK, far_off())
    assert lesson.control.state is State.FINISHED, lesson.control.reason
    # Nothing counts until a person has looked at the pictures.
    assert not taught.measured and [e.per_mm for e in taught.eyes] == [PER_MM, PER_MM]
    lesson.keep()
    again = Taught(tmp_path, TWO, PER_MM)
    for known in (taught, again):
        assert known.measured and known.trays_done and len(known.backs) == 1
        assert [e.per_mm / PER_MM for e in known.eyes] == pytest.approx([1.08, 0.9], abs=0.003)
        assert known.trays_at == pytest.approx(since, abs=1)
    # The cut-outs are the whole card and nothing else, and so are those that come after.
    ring = far_off()
    ring.faces["front"] = (card(3), 180.0)
    for camera, eye in enumerate(again.eyes):
        ring.trays[ring._tray(TWO.camera_places[camera])] = ["front"]
        seen = eye.look(ring._tray(TWO.camera_places[camera]), eye_photo(ring, camera))
        assert seen.facing.name == "DOWN" and np.abs(seen.card[30:-30, 8:18].mean((0, 1)) - (235, 205, 60)).max() < 12


def eye_photo(ring, camera):
    from cardsorter.eye import as_picture

    return as_picture(ring.photo_at(camera))


def test_a_camera_at_the_wrong_height_is_told_about(tmp_path):
    for nearer in (1.3, 0.8):
        taught = Taught(tmp_path / str(nearer), TWO, PER_MM)
        ring = ring_with(["back"], [])
        ring.nearer = {1: nearer}
        teach(taught, TRAYS, ring)
        lesson = teach(taught, BACK, ring)
        assert lesson.control.state is State.STOPPED and "Camera 2" in lesson.control.reason
        assert "height" in lesson.control.reason or "didn't see" in lesson.control.reason
        assert lesson.found == [] and not taught.measured


def test_new_tray_pictures_ask_for_a_new_measurement(known):
    assert known.measured
    teach(known, TRAYS, far_off())
    assert not known.measured and len(known.backs) == 1
    lesson = teach(known, BACK, far_off())
    lesson.keep()
    # The same back takes the place of the one from before.
    assert known.measured and len(known.backs) == 1
    # Another back gets its own place.
    known.add_back([255 - found for found in lesson.found])
    assert len(known.backs) == 2


def test_a_sleeved_card_does_not_measure(known):
    sleeved = replace(TWO, kind="sleeved")
    before = [e.per_mm for e in known.eyes]
    lesson = teach(known, BACK, ring_with(["back"], [], settings=sleeved), sleeved)
    assert lesson.found and lesson.eyes == []
    lesson.keep()
    assert [e.per_mm for e in known.eyes] == before and known.measured


def test_a_new_feeder_only_needs_its_own_camera_shown(known, tmp_path):
    four = RingSettings(feeders=(0, 5, 10, 15))
    more = Taught(tmp_path, four, PER_MM)
    assert [len(e.empty) for e in more.eyes] == [20, 0, 20, 0] and not more.trays_done
    assert all(len(e.backs) == 2 for e in more.eyes)
    assert teach(more, TRAYS, ring_with([], [], [], [], settings=four), four).control.state is State.FINISHED
    # And going back to two keeps what the others know.
    assert Taught(tmp_path, TWO, PER_MM).trays_done
    teach(Taught(tmp_path, TWO, PER_MM), TRAYS, ring_with())
    assert Taught(tmp_path, four, PER_MM).trays_done


def test_damaged_pictures_or_another_camera_height_mean_it_asks_again(known, tmp_path):
    assert not Taught(tmp_path, TWO, PER_MM + 1).trays_done
    for name in ("trays.npz", "backs.npz"):
        raw = (tmp_path / name).read_bytes()
        (tmp_path / name).write_bytes(raw[: len(raw) // 2])
    again = Taught(tmp_path, TWO, PER_MM)
    assert not again.trays_done and again.backs == {}


# -- the buttons ---------------------------------------------------------------------


class NoLink:
    def setups(self):
        raise OSError

    def report(self, status, messages, moved):
        self.last = json.loads(json.dumps(status))
        return {"heard": [m["id"] for m in messages]}


@pytest.fixture
def page(tmp_path):
    app, rings = NoLink(), []

    def ring(settings):
        rings.append(ring_with(["back"], []))
        return rings[-1]

    machine = Machine(app, None, TWO, taught=Taught(tmp_path, TWO, PER_MM), ring=ring)
    threading.Thread(target=machine.work, daemon=True).start()
    server = serve(machine, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(path, body=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}{path}",
            data=None if body is None else json.dumps(body).encode(), headers={"X-Sorter": "1"},
        )
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def until(state):
        end = time.monotonic() + 20
        while time.monotonic() < end:
            cameras = json.loads(call("/status")[1])["cameras"]
            if cameras["lesson"]["state"] == state:
                return cameras
            if cameras["lesson"]["state"] == "stopped":
                break
            time.sleep(0.01)
        raise AssertionError(cameras)

    yield machine, app, call, until
    machine.close()
    server.shutdown()
    server.server_close()


def test_from_the_screen(page):
    machine, app, call, until = page
    no = call("/start", {"setup": 0, "kind": "raw"})
    assert no[0] == 409 and b"empty trays first" in no[1]
    assert b"empty trays first" in call("/teach", {"what": "back"})[1]
    assert call("/teach", {"what": "trays"})[0] == 200
    assert b"with the cameras first" in call("/start", {"setup": 0, "kind": "raw"})[1]
    until("finished")
    machine.report()
    # The card app and the phone aren't bothered with it.
    assert app.last["state"] == "ready" and app.last["messages"] == []
    assert json.loads(call("/teach/done", {"keep": True})[1])["cameras"]["trays"] is True
    assert b"back of a card first" in call("/start", {"setup": 0, "kind": "raw"})[1]

    assert b"back of a raw card" in call("/teach", {"what": "back", "kind": "sleeved"})[1]
    # Not good: nothing is kept.
    call("/teach", {"what": "back"})
    assert until("finished")["lesson"]["found"] == 2
    status, raw = call("/picture/new/1?123")
    assert status == 200 and raw[:2] == b"\xff\xd8"
    assert call("/picture/new/2")[0] == call("/picture/new/x")[0] == call("/picture/back/none")[0] == 404
    assert json.loads(call("/teach/done", {"keep": False})[1])["cameras"]["backs"] == []

    call("/teach", {"what": "back"})
    until("finished")
    (name,) = json.loads(call("/teach/done", {"keep": True})[1])["cameras"]["backs"]
    assert call(f"/picture/back/{name}")[0] == 200
    assert json.loads(call("/teach/forget", {"back": name})[1])["cameras"]["backs"] == []


def test_stopping_a_lesson(page):
    machine, _, call, until = page
    machine._ring = lambda settings: slow(ring_with())
    call("/teach", {"what": "trays"})
    assert b"Stop it first" in call("/teach/done", {"keep": False})[1]
    call("/stop", {})
    until("stopped")
    call("/teach/done", {"keep": False})
    assert machine.status()["cameras"]["lesson"] is None and not machine.status()["cameras"]["trays"]


def slow(ring):
    tick = ring.sleep
    ring.sleep = lambda seconds: (tick(seconds), time.sleep(seconds / 10))
    return ring


def test_a_machine_without_cameras_to_set_up():
    machine = Machine(NoLink(), None)
    assert machine.status()["cameras"] is None
    with pytest.raises(Refused, match="no cameras"):
        machine.teach(TRAYS)
