"""The eye over the trays, on drawn cards: no pictures of real ones are kept here. How it does on those is
printed by scripts/train_facing.py."""

import json
import random
import time

import cv2
import numpy as np
import pytest

from cardsorter.brain import Answer
from cardsorter.control import Control
from cardsorter.drawn import back, card, photo
from cardsorter.eye import Eye, Facing, as_jpeg, as_picture
from cardsorter.looking import EyeBrain
from cardsorter.ring import RingSorter
from cardsorter.settings import CHECK_ME, RingSettings
from cardsorter.sim import SimCard, SimRing

PER_MM = 10.0


@pytest.fixture
def eye():
    e = Eye(PER_MM)
    for tray in range(20):
        e.learn_empty(tray, photo())
    e.learn_back(0, photo(back()))
    return e


def test_it_sees_which_way_a_card_lies(eye):
    for seed in range(12):
        rng = random.Random(seed)
        where = dict(off=(rng.uniform(-6, 6), rng.uniform(-5, 5)), light=rng.uniform(0.9, 1.1), seed=seed)
        lean = rng.uniform(-4, 4)
        one = eye.look(3, photo(card(seed), lean, **where))
        other = eye.look(3, photo(card(seed), 180 + lean, **where))
        assert {one.facing, other.facing} == {Facing.UP, Facing.DOWN}, seed
        # Whichever way it lay, the cut-out stands the right way up.
        assert np.abs(one.card.astype(int) - other.card.astype(int)).mean() < 12
        assert eye.look(3, photo(back(), lean, **where)).facing is Facing.BACK
        assert eye.look(3, photo(back(), 180 + lean, **where)).facing is Facing.BACK


def test_the_cut_out_is_the_card_and_nothing_else(eye):
    seen = eye.look(0, photo(card(1), 3, off=(5, -4)))
    assert seen.card.shape == (880, 630, 3)
    wanted = card(1)
    assert np.abs(cv2.blur(seen.card, (15, 15)).astype(int) - cv2.blur(wanted, (15, 15)).astype(int)).mean() < 10


def test_an_empty_tray_and_a_card_as_dark_as_the_tray(eye):
    assert eye.look(0, photo(seed=5)).facing is Facing.EMPTY
    assert eye.look(0, photo(light=1.15, seed=5)).facing is Facing.EMPTY
    assert eye.look(0, photo(card(2, border=(100, 100, 100)), 0)).facing in (Facing.UP, Facing.DOWN)


def wait(question):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        if question.answer() or question.lost():
            return question.answer()
        time.sleep(0.005)
    raise AssertionError("no answer")


def test_it_sorts_by_which_way_up_alone(eye):
    brain = EyeBrain([eye])
    up, down = (as_jpeg(photo(card(1), t)) for t in (0, 180))
    bins = [wait(brain.ask(p, 0, 4)).bin for p in (up, down, as_jpeg(photo(back())))]
    assert sorted(bins[:2]) == [1, 2] and bins[2] == 3
    nothing = wait(brain.ask(as_jpeg(photo()), 0, 4))
    assert (nothing.bin, nothing.empty) == (CHECK_ME, True)


def test_what_it_cannot_look_at_goes_to_check_me(eye):
    brain = EyeBrain([eye])
    for bad in (wait(brain.ask(b"no picture", 0, 0)), wait(brain.ask(as_jpeg(photo(card())), 0, 99))):
        assert bad.bin == CHECK_ME and "could not be looked at" in bad.reason and not bad.empty


def test_it_wants_to_be_shown_a_back_first():
    with pytest.raises(ValueError, match="back of a card"):
        EyeBrain([Eye(PER_MM)])


class Asked:
    photo_id = "from the app"

    def __init__(self):
        self.off = True

    def answer(self):
        return None if self.off else Answer(4)

    def lost(self):
        return self.off

    def again(self):
        self.off = False


class AppSide:
    def __init__(self):
        self.got = []

    def ask(self, photo, camera=0, tray=0):
        self.got.append(photo)
        return Asked()


def test_the_app_gets_the_card_alone_and_no_backs(eye):
    app = AppSide()
    brain = EyeBrain([eye], app)
    said = wait(brain.ask(as_jpeg(photo(back())), 0, 0))
    assert (said.bin, said.reason) == (CHECK_ME, "It lies face down.") and app.got == []
    question = brain.ask(as_jpeg(photo(card(1))), 0, 0)
    assert wait(question) is None and question.lost()
    question.again()
    assert question.answer() == Answer(4) and question.photo_id == "from the app"
    assert as_picture(app.got[0]).shape == (880, 630, 3) and len(app.got[0]) < 400_000


def test_every_photo_comes_with_its_camera_and_its_tray():
    """The eye compares with that very tray without a card."""
    settings = RingSettings(feeders=(0, 5, 10, 15))
    cards = [SimCard(f"c{i}", 1) for i in range(40)]
    ring = SimRing([cards[i::4] for i in range(4)], settings)
    told = []

    class Brain:
        def ask(self, photo, camera=0, tray=0):
            told.append((camera, tray, ring.trays[tray][:], photo.decode()))

            class Question:
                photo_id = photo.decode()
                answer = staticmethod(lambda: Answer(1))
                lost = staticmethod(lambda: False)

            return Question()

    control = Control()
    control.resume()
    RingSorter(ring, Brain(), control, ["a"], settings).run()
    assert len(told) == 40 and {c for c, *_ in told} == {0, 1, 2, 3}
    assert all(inside == [name] for _, _, inside, name in told), json.dumps(told[:3])
