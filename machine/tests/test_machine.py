"""The whole machine: its buttons, its messages for the phone, and the page on its own screen."""

import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from cardsorter.machine import Machine, Refused
from cardsorter.screen import serve
from cardsorter.settings import RingSettings
from cardsorter.sim import SimBrain, SimCard, SimRing


class PretendApp:
    def __init__(self):
        self.on, self.pause, self.deaf = True, False, False
        self.got, self.finished, self.last = [], [], None
        #: Cards it was told about, and photos it doesn't know yet.
        self.moved, self.unknown = [], set()

    def _link(self):
        if not self.on:
            raise OSError("no link")

    def setups(self):
        self._link()
        return [
            {"id": 7, "name": "Two piles", "piles": ["Keep", "Bulk"]},
            {"id": 8, "name": "Too many", "piles": [str(i) for i in range(20)]},
        ]

    def start(self, setup_id):
        self._link()
        return 40

    def finish(self, run_id):
        self._link()
        self.finished.append(run_id)

    def report(self, status, messages, moved):
        self._link()
        self.moved += moved
        json.dumps(status)
        self.last = status
        self.got += [m["text"] for m in messages]
        pause, self.pause = self.pause, False
        heard = [m["id"] for m in messages] + [m["photo_id"] for m in moved if m["photo_id"] not in self.unknown]
        return {"heard": [] if self.deaf else heard, "pause": pause}


class Rig:
    def __init__(self, bins=(1,) * 100, holds=20):
        self.app, self.rings, self.bins, self.made_for = PretendApp(), [], bins, []
        self.machine = Machine(
            self.app, self.make, RingSettings(bin_holds=holds),
            emptied=lambda n: self.rings[-1].put_back(n),
        )
        self.gate = threading.Event()
        self.gate.set()
        threading.Thread(target=self.machine.work, daemon=True).start()

    def make(self, settings, run_id, piles):
        self.made_for.append(run_id)
        cards = [SimCard(f"c{i}", b) for i, b in enumerate(self.bins)]
        ring = SimRing([cards[::2], cards[1::2]], settings)
        sleep = ring.sleep

        def slower(seconds):
            self.gate.wait()
            sleep(seconds)
            if self.machine.control.state.value != "running":
                time.sleep(0.001)

        ring.sleep = slower
        self.rings.append(ring)
        return ring, SimBrain(ring, cards)

    def until(self, state):
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if self.machine.status()["state"] == state:
                return self.machine.status()
            time.sleep(0.005)
        raise AssertionError(f"{self.machine.status()} never became {state}")


@pytest.fixture
def rig():
    made = []

    def build(**kw):
        made.append(Rig(**kw))
        return made[-1]

    yield build
    for r in made:
        r.gate.set()
        r.machine.close()


def test_the_app_hears_of_cards_it_sent_to_check_me(rig, monkeypatch):
    monkeypatch.setattr("cardsorter.machine.TELL_TIMES", 3)
    r = rig(bins=(1,) * 60, holds=100)
    make = r.make

    def sticky(*args):
        ring, brain = make(*args)
        ring.sticky[3] = 1
        return ring, brain

    r.machine._make = sticky
    r.machine.start(7, "raw")
    r.until("finished")
    (name,) = r.rings[0].bins[0]
    told = {"run_id": 40, "photo_id": name, "why": "stuck"}
    # No link, then an app that is still looking at the photo.
    r.app.on = False
    r.machine.report()
    r.app.on, r.app.unknown = True, {name}
    r.machine.report()
    r.app.unknown = set()
    r.machine.report()
    r.machine.report()
    assert r.app.moved == [told, told]
    # One the app never got isn't told for ever, also after the run.
    r.machine._moved[name], r.app.unknown = told | {"told": 0}, {name}
    r.machine.end()
    for _ in range(5):
        r.machine.report()
    assert r.app.moved == [told] * 5


def test_a_run_from_choosing_to_choosing_again(rig):
    r = rig()
    assert r.machine.status()["state"] == "ready"
    r.machine.start(7, "raw")
    done = r.until("finished")
    assert done["cards"] == 100 and done["check_me"] == 0
    r.machine.report()
    assert r.app.got[0] == "Bin 1 is full. Keep now goes in bin 3."
    assert r.app.got[-1].startswith("Done. 100 cards sorted")
    r.machine.end()
    assert r.app.finished == [40] and r.machine.status()["state"] == "ready"


def test_messages_wait_for_the_app_and_arrive_once(rig):
    r = rig()
    r.machine.start(7, "raw")
    r.until("finished")
    r.app.on = False
    r.machine.report()
    assert r.machine.status()["app_ok"] is False and r.app.got == []
    r.app.on, r.app.deaf = True, True
    r.machine.report()
    first = list(r.app.got)
    r.app.deaf = False
    r.machine.report()
    assert r.app.got == first * 2  # the app knows them by their id and rings the phone once
    r.machine.report()
    assert r.app.got == first * 2


def test_the_app_can_pause_it_but_not_start_it(rig):
    r = rig(bins=(1, 2) * 3000, holds=5000)
    r.machine.start(7, "raw")
    r.app.pause = True
    r.machine.report()
    assert r.until("paused")["reason"] == "Paused from the app."
    r.machine.report()
    assert r.machine.status()["state"] == "paused"
    r.machine.resume()
    r.until("running")


def test_a_bin_emptied_on_the_screen_lets_it_go_on(rig):
    r = rig(bins=(1,) * 400, holds=20)
    r.machine.start(7, "raw")
    s = r.until("paused")
    assert "No bin left for Keep" in s["reason"]
    r.machine.report()
    assert any("No bin left" in t for t in r.app.got)
    for number in range(1, 20):
        if number != 2:
            r.machine.bin(number, emptied=True)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and any(b["count"] for b in r.machine.status()["bins"] if b["number"]):
        time.sleep(0.01)
    r.machine.resume()
    assert r.until("finished")["cards"] == 400


def test_a_bin_emptied_while_it_is_finished_is_noticed(rig):
    r = rig(bins=(1,) * 20, holds=20)
    r.machine.start(7, "raw")
    r.until("finished")
    ring = r.rings[-1]
    ring.take_out(1)
    time.sleep(0.2)
    assert not next(b for b in r.machine.status()["bins"] if b["number"] == 1)["there"]
    ring.put_back(1)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        b = next(b for b in r.machine.status()["bins"] if b["number"] == 1)
        if b["there"]:
            break
        time.sleep(0.01)
    assert b["there"] and b["count"] == 0 and not b["full"]


def test_stopping_by_hand_sends_no_message(rig):
    r = rig(bins=(1, 2) * 3000, holds=5000)
    r.machine.start(7, "raw")
    with pytest.raises(Refused, match="Stop it first"):
        r.machine.end()
    r.machine.stop()
    r.until("stopped")
    time.sleep(0.05)
    r.machine.report()
    assert r.app.got == []
    r.machine.end()
    assert r.machine.status()["state"] == "ready"


def test_what_it_refuses(rig):
    r = rig()
    with pytest.raises(Refused, match="Choose what"):
        r.machine.resume()
    with pytest.raises(Refused, match="too many piles"):
        r.machine.start(8, "raw")
    with pytest.raises(Refused, match="raw, sleeved"):
        r.machine.start(7, "coins")
    r.app.on = False
    with pytest.raises(Refused, match="Can't reach the card app"):
        r.machine.start(7, "raw")


def test_which_way_up_needs_no_card_app(rig):
    r = rig(bins=(1, 2, 3) * 20)
    r.app.on = False
    assert [(s["id"], s["piles"]) for s in r.machine.setups()] == [
        (0, ["Right way up", "Upside down", "Face down"])
    ]
    r.machine.start(0, "raw")
    done = r.until("finished")
    assert done["cards"] == 60 and done["run"] == {"id": 0, "name": "Which way up", "kind": "raw"}
    assert r.made_for == [None]
    r.app.on = True
    r.machine.report()
    assert r.app.last["run"]["name"] == "Which way up"
    r.machine.end()
    assert r.app.finished == [] and r.machine.status()["state"] == "ready"


# -- the page -----------------------------------------------------------------------


@pytest.fixture
def page(rig):
    r = rig()
    server = serve(r.machine, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(path, body=None, **headers):
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}{path}",
            data=None if body is None else json.dumps(body).encode(),
            headers={"X-Sorter": "1"} | headers if body is not None else headers,
        )
        try:
            with urllib.request.urlopen(request) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    yield r, call
    server.shutdown()
    server.server_close()


def test_the_screen_shows_and_starts(page):
    r, call = page
    assert b"<title>Card sorter" in call("/")[1]
    assert call("/archivo.woff2")[0] == 200
    assert json.loads(call("/setups")[1])[1]["fits"] is False
    status, body = call("/start", {"setup": 7, "kind": "raw"})
    assert status == 200 and json.loads(body)["run"]["name"] == "Two piles"
    r.until("finished")
    assert json.loads(call("/status")[1])["cards"] == 100


def test_the_screen_says_what_is_wrong(page):
    r, call = page
    assert call("/resume", {}) == (409, b'{"error": "Choose what to sort first."}')
    assert call("/start", {"setup": "x"})[0] == 400
    assert call("/nothing", {})[0] == 404
    r.app.on = False
    status, body = call("/setups")
    assert status == 200 and [s["name"] for s in json.loads(body)] == ["Which way up"]
    assert json.loads(call("/status")[1])["app_ok"] is False


def test_another_website_cannot_press_the_buttons(page):
    _, call = page
    assert call("/pause", {}, **{"X-Sorter": ""})[0] == 403
    assert call("/status", Host="evil.example")[0] == 403


def test_toploaders_run_below_full_speed():
    from cardsorter.settings import RingSettings

    used = []

    class App:
        def setups(self): return [{"id": 1, "name": "x", "piles": ["a"]}]
        def start(self, setup_id): return 1

    def make(settings, run_id, piles):
        used.append(settings.speed)
        from cardsorter.sim import SimBrain, SimRing
        hw = SimRing([[], []], settings)
        return hw, SimBrain(hw, [])

    from cardsorter.machine import Machine
    for kind in ("raw", "toploader"):
        Machine(App(), make, RingSettings(speed="full")).start(1, kind)
    assert used == ["full", "quick"]
