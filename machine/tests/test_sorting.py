"""Both sides against the pretend machine: right bins, nothing harmed, and what happens when it goes wrong."""

import pytest

from cardsorter.__main__ import pretend
from cardsorter.arm import ArmSorter
from cardsorter.belt import BeltSorter
from cardsorter.control import Control, State
from cardsorter.settings import CHECK_ME, BeltSettings
from cardsorter.sim import SimArm, SimBelt, SimBrain, SimCard


def arm(cards, **kw):
    hw, control = SimArm(cards), Control()
    brain = SimBrain(hw, cards, **kw)
    return hw, brain, control, ArmSorter(hw, brain, control)


def belt(cards, **kw):
    hw, control = SimBelt(cards), Control()
    brain = SimBrain(hw, cards, **kw)
    return hw, brain, control, BeltSorter(hw, brain, control)


def cards(*bins, **kw):
    return [SimCard(f"c{i}", b, **kw) for i, b in enumerate(bins)]


SIDES = pytest.mark.parametrize("side", [arm, belt])


@pytest.mark.parametrize("side", ["arm", "belt"])
@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("trouble", [0.0, 0.08])
def test_every_card_lands_in_its_bin_or_check_me(side, seed, trouble):
    said = pretend(side, 150, seed, trouble)
    assert said["state"] == "finished"
    assert said["harm"] == []
    assert said["wrong_bin"] == []
    assert said["missing"] == []
    if not trouble:
        assert said["sent_to_check"] == 0


@SIDES
def test_nothing_moves_until_resume(side):
    hw, _, control, sorter = side(cards(1, 2))
    sorter.run()
    assert control.state is State.STOPPED
    assert hw.now() == 0 and hw.bins == {}


@SIDES
@pytest.mark.parametrize("when", [0.5, 3.4, 4.1, 5.0, 6.3, 8.2])
def test_a_stop_button_stops_it_and_only_resume_starts_it(side, when):
    hw, _, control, sorter = side(cards(1, 2, 3, 4, 5, 1, 2, 3))

    def press(now):
        if now >= when:
            hw.powered = False

    hw.script = press
    control.resume()
    sorter.run()
    assert control.state is State.STOPPED and "power" in control.reason
    assert len(hw.halted) == 1
    assert hw.now() < when + 0.05
    # Power comes back when the button is released. It must still stand still.
    hw.script, hw.powered = None, True
    before = hw.now()
    sorter.run()
    assert hw.now() == before
    assert hw.harm == []


@SIDES
def test_a_stop_from_the_screen_works_during_a_pause_too(side):
    hw, _, control, sorter = side(cards(1, 2, 3))

    def person(now):
        if control.state is State.RUNNING:
            control.ask_pause()
        elif control.state is State.PAUSED:
            control.stop("Stopped by you.")

    hw.script = person
    control.resume()
    sorter.run()
    assert (control.state, control.reason) == (State.STOPPED, "Stopped by you.")
    assert hw.halted


@SIDES
def test_a_pause_keeps_every_card_and_waits(side):
    sent = cards(1, 2, 3, 4, 5, 1)
    hw, _, control, sorter = side(sent)
    paused = []

    def person(now):
        if 6 < now < 6.02:
            control.ask_pause()
        if control.state is State.PAUSED:
            paused.append(now)
            if now - paused[0] > 30:
                control.resume()

    hw.script = person
    control.resume()
    sorter.run()
    assert paused[-1] - paused[0] >= 30
    assert control.state is State.FINISHED
    assert {n: b for b, names in hw.bins.items() for n in names} == {c.name: c.bin for c in sent}


@SIDES
def test_a_slow_app_means_check_me(side):
    hw, _, control, sorter = side(cards(1, 2, 3), think_time=60)
    control.resume()
    sorter.run()
    assert hw.bins == {CHECK_ME: ["c0", "c1", "c2"]}
    assert hw.harm == []


@SIDES
def test_losing_the_app_pauses_and_asks_again_after_resume(side):
    sent = cards(1, 2, 3, 4)
    hw, brain, control, sorter = side(sent)
    reasons = []

    def outage(now):
        if 5 < now < 5.02:
            brain.offline = True
        if control.state is State.PAUSED:
            reasons.append(control.reason)
            brain.offline = False
            control.resume()

    hw.script = outage
    control.resume()
    sorter.run()
    assert "Lost touch" in reasons[0]
    assert {n: b for b, names in hw.bins.items() for n in names} == {c.name: c.bin for c in sent}


@SIDES
def test_a_bug_turns_the_motors_off(side):
    hw, brain, control, sorter = side(cards(1))
    brain.ask = lambda photo: 1 / 0
    control.resume()
    with pytest.raises(ZeroDivisionError):
        sorter.run()
    assert hw.halted and control.state is State.STOPPED


# -- arm ----------------------------------------------------------------------


@pytest.mark.parametrize("break_it, why", [
    (lambda hw: setattr(hw, "scale_works", False), "scale"),
    (lambda hw: setattr(hw, "pressure_is", -35.0), "too strong"),
    (lambda hw: setattr(hw, "pressure_is", None), "suction sensor"),
])
def test_arm_stops_on_a_bad_reading(break_it, why):
    hw, _, control, sorter = arm(cards(1, 2, 3))
    hw.script = lambda now: now > 4 and break_it(hw)
    control.resume()
    sorter.run()
    assert control.state is State.STOPPED and why in control.reason


def test_arm_stops_when_it_loses_a_card_on_the_way():
    hw, _, control, sorter = arm(cards(1, 2, 3))

    def leak(now):
        if hw.held and hw.swing != -180:
            hw.pressure_is = 0.0

    hw.script = leak
    control.resume()
    sorter.run()
    assert "lost a card" in control.reason


def test_arm_stops_when_a_hand_presses_on_the_moving_tray():
    hw, _, control, sorter = arm(cards(*[1] * 10))
    moves = hw.start_move

    def start_move(**kw):
        moves(**kw)
        hw.extra_weight = 300.0 if kw.get("feed") else 0.0

    hw.start_move = start_move
    control.resume()
    sorter.run()
    assert "pressed on the card tray" in control.reason


def test_arm_sends_two_clinging_cards_to_check_me():
    sent = cards(1, 2, 3)
    sent[0].clings = True
    hw, _, control, sorter = arm(sent)
    control.resume()
    sorter.run()
    assert hw.bins == {CHECK_ME: ["c0", "c1"], 3: ["c2"]}


def test_arm_tries_three_times_then_asks_for_help():
    hw, _, control, sorter = arm(cards(4, 2))
    hw.weak_picks = 3
    helped = []

    def person(now):
        if control.state is State.PAUSED:
            helped.append(control.reason)
            control.resume()

    hw.script = person
    control.resume()
    sorter.run()
    assert len(helped) == 1 and "couldn't pick up" in helped[0]
    assert hw.bins == {4: ["c0"], 2: ["c1"]}
    assert hw.harm == []


def test_arm_never_turns_while_it_is_down():
    hw, _, control, sorter = arm(cards(1))
    control.resume()
    sorter.run()
    control.resume()
    sorter._lift = 10.0
    with pytest.raises(Exception, match="turn while it was down"):
        sorter._go(swing=0.0)
    assert hw.harm == []


# -- belt ---------------------------------------------------------------------


@pytest.mark.parametrize("bins", [
    [1] * 12, [2] * 12, [10] * 12, [1, 1, 2, 2, 1, 1], [9, 1, 9, 1, 9, 1], [10, 9, 8, 7, 6, 5, 4, 3, 2, 1],
])
def test_pushers_always_cross_between_cards(bins):
    sent = cards(*bins)
    hw, _, control, sorter = belt(sent)
    control.resume()
    sorter.run()
    assert hw.harm == []
    assert {n: b for b, names in hw.bins.items() for n in names} == {c.name: c.bin for c in sent}


def test_belt_stops_without_its_thickness_sensor():
    hw, _, control, sorter = belt(cards(1, 2, 3))
    hw.script = lambda now: now > 3 and setattr(hw, "nip_works", False)
    control.resume()
    sorter.run()
    assert control.state is State.STOPPED and "thickness sensor" in control.reason


def test_belt_stops_when_the_camera_sees_no_card():
    hw, _, control, sorter = belt(cards(1, 2))
    hw.camera_sees = False
    control.resume()
    sorter.run()
    assert control.state is State.STOPPED and "camera sees none" in control.reason


def test_belt_does_not_ask_the_app_about_two_cards_at_once():
    sent = cards(1, 2, 3)
    sent[0].clings = True
    hw, brain, control, sorter = belt(sent)
    control.resume()
    sorter.run()
    assert brain.asked == ["c2"]
    assert hw.bins == {CHECK_ME: ["c0", "c1"], 3: ["c2"]}


def test_belt_pauses_at_a_full_bin_and_no_bin_gets_more():
    hw, _, control, sorter = belt(cards(*[3] * 60))
    fullest, reasons = [], []

    def person(now):
        if control.state is State.PAUSED:
            assert hw.lift == 0
            reasons.append(control.reason)
            fullest.append(len(hw.bins[3]))
            hw.bins[3] = []
            control.resume()

    hw.script = person
    control.resume()
    sorter.run()
    assert fullest == [25, 25] and "bin 3" in reasons[0]
    assert len(hw.bins[3]) == 10


def test_belt_refuses_sizes_that_would_crush_a_card():
    with pytest.raises(ValueError, match="too close together"):
        BeltSettings(pitch=124.0).check()


def test_a_card_just_ahead_of_two_stuck_ones_is_not_pushed():
    sent = cards(3, 1, 2, 4)
    sent[1].clings = True
    hw, _, control, sorter = belt(sent)
    control.resume()
    sorter.run()
    assert hw.harm == []
    assert hw.bins == {CHECK_ME: ["c0", "c1", "c2"], 4: ["c3"]}


def test_belt_keeps_its_speed():
    assert pretend("belt", 150)["seconds"] < 240
