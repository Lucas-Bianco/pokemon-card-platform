"""The tray ring against the pretend machine: right piles, full bins, and what happens when it goes wrong."""

import random
from dataclasses import replace

import pytest

from cardsorter import settings
from cardsorter.bins import Bins, Nowhere
from cardsorter.control import Control, State
from cardsorter.ring import RingSorter
from cardsorter.settings import CHECK_ME, RingSettings
from cardsorter.sim import SimBrain, SimCard, SimRing


@pytest.fixture
def small_bins(monkeypatch):
    """Bins that are full at 20 cards, so that a test is quick."""
    monkeypatch.setitem(settings.KINDS, "raw", replace(settings.KINDS["raw"], ring_bin_full=20))


class Rig:
    def __init__(self, piles, names=5, feeders=(0, 10), person=None, think_time=0.6, **kw):
        """`piles` is a list of bin numbers for each feeder, or of cards."""
        s = RingSettings(feeders=feeders, **kw)
        self.sent = [
            [c if isinstance(c, SimCard) else SimCard(f"f{i}c{k}", c) for k, c in enumerate(pile)]
            for i, pile in enumerate(piles)
        ]
        self.hw = SimRing(self.sent, s)
        flat = [c for p in self.sent for c in p]
        self.brain = SimBrain(self.hw, flat, think_time)
        self.control, self.told, self.paused = Control(), [], []
        self.taken: list[tuple[int, str]] = []
        self.log = []
        self.sorter = RingSorter(
            self.hw, self.brain, self.control, [f"pile {n}" for n in range(1, names + 1)], s,
            log=self.log.append, tell=lambda text, urgent: self.told.append((text, urgent)),
        )
        self.person, self.busy_until, self.emptying = person, None, 0
        self.hw.script = self._script

    def _script(self, now):
        if self.busy_until is not None:
            if now >= self.busy_until:
                self.busy_until = None
                self.hw.put_back(self.emptying)
                self.control.resume()
            return
        if self.control.state is State.PAUSED:
            self.paused.append(self.control.reason)
            if len(self.paused) > 200:
                self.control.stop("The test gave up.")
            elif self.person is None:
                self.control.stop("Nobody there.")
            else:
                self.person(self)

    def run(self):
        self.control.resume()
        self.sorter.run()
        return self.carry_on()

    def carry_on(self):
        """Taking a bin out stops it. It goes on once the bin is back and Resume is pressed."""
        while self.control.state is State.STOPPED and self.busy_until is not None:
            while self.busy_until is not None:
                self.sorter.idle()
            self.sorter.run()
        return self

    def empty_and_resume(self, number):
        """Takes three seconds, and presses Resume the moment the bin is back."""
        self.taken += [(number, n) for n in self.hw.take_out(number)]
        self.busy_until, self.emptying = self.hw.now() + 3, number

    def pile_of_bin(self):
        return {n: b.pile for n, b in self.sorter.bins.bins.items()}

    def landed(self):
        out = {}
        for number, names in self.hw.bins.items():
            for name in names:
                out[name] = number
        return out


def right(rig, name, number):
    """Whether a card lies with its pile, or in check me. That can have a second bin too."""
    return rig.sorter.bins.bins[number].pile in (CHECK_ME, wants(rig)[name])


def wants(rig):
    return {c.name: c.bin for p in rig.sent for c in p}


@pytest.mark.parametrize("feeders", [(0,), (0, 10), (0, 5, 10, 15)])
@pytest.mark.parametrize("trouble", [0.0, 0.06])
@pytest.mark.parametrize("seed", range(8))
def test_every_card_lands_with_its_pile_or_in_check_me(feeders, trouble, seed):
    rng = random.Random(seed)
    piles = [
        [
            SimCard(f"f{i}c{k}", rng.randint(0, 19), clings=rng.random() < trouble, slips=rng.random() < trouble)
            for k in range(120 // len(feeders))
        ]
        for i in range(len(feeders))
    ]
    rig = Rig(piles, names=19, feeders=feeders, person=lambda r: r.control.resume()).run()
    assert rig.control.state is State.FINISHED
    assert rig.hw.harm == []
    landed, want = rig.landed(), wants(rig)
    assert set(landed) == set(want)
    assert [n for n, b in landed.items() if b not in (want[n], CHECK_ME)] == []
    if not trouble:
        assert landed == want


def test_a_stack_of_mostly_one_thing_spreads_over_free_bins_without_stopping(small_bins):
    rig = Rig([[1] * 45 + [2] * 5, [1] * 45 + [3] * 5], names=5).run()
    assert rig.control.state is State.FINISHED and rig.paused == []
    assert rig.hw.harm == []
    want, pile = wants(rig), rig.pile_of_bin()
    assert all(pile[number] == want[name] for name, number in rig.landed().items())
    ones = [n for n, p in pile.items() if p == 1]
    assert len(ones) >= 5 and ones[0] == 1 and min(ones[1:]) >= 6  # not the bins of piles 2 to 5
    assert max(len(rig.hw.bins[n]) for n in ones) == 20
    assert any(t.startswith("Bin 1 is full. pile 1 ") for t, _ in rig.told)


def test_it_borrows_the_bin_of_a_pile_that_never_came(small_bins):
    rig = Rig([[1] * 60, [1] * 60], names=19).run()
    assert rig.control.state is State.FINISHED
    assert sorted(n for n, p in rig.pile_of_bin().items() if p == 1) == [1, 15, 16, 17, 18, 19]


def test_a_late_pile_whose_bin_was_borrowed_gets_another(small_bins):
    rig = Rig([[1] * 50 + [19, 19], []], names=19).run()
    pile = rig.pile_of_bin()
    assert pile[19] == 1  # borrowed
    want = wants(rig)
    assert rig.control.state is State.FINISHED
    assert all(pile[number] == want[name] for name, number in rig.landed().items())


def test_with_no_bin_left_it_stops_tells_you_and_goes_on_after_one_is_emptied(small_bins):
    def person(rig):
        assert "No bin left for pile 1" in rig.control.reason
        rig.empty_and_resume(1)

    rig = Rig([[1] * 200, [1] * 200], names=1, person=person).run()
    assert rig.control.state is State.FINISHED
    assert rig.hw.harm == [] and rig.hw.fullest == 20
    assert any("No bin left" in text and urgent for text, urgent in rig.told)
    assert len(rig.landed()) + len(rig.taken) == 400
    assert not rig.hw.bins.get(CHECK_ME)


def test_resume_without_emptying_anything_only_stops_again(small_bins):
    tries = []

    def person(rig):
        tries.append(sum(len(b) for b in rig.hw.bins.values()))
        if len(tries) < 4:
            rig.control.resume()
        else:
            rig.control.stop("Enough.")

    rig = Rig([[1] * 200, [1] * 200], names=1, person=person).run()
    # Stops just short, so that no card is left in a tray without a bin.
    assert tries == [378] * 4 and rig.hw.harm == []
    assert not rig.hw.bins.get(CHECK_ME)


def test_it_can_send_the_rest_to_check_me_instead(small_bins):
    rig = Rig([[1] * 195, [1] * 195], names=1, spill=True).run()
    assert rig.control.state is State.FINISHED and rig.paused == []
    assert len(rig.hw.bins[CHECK_ME]) == 10
    assert sum(c.bin == CHECK_ME and c.wanted == 1 for c in rig.log) == 10
    assert misplaced(rig) == {n: "full" for n in rig.hw.bins[CHECK_ME]}


def misplaced(rig):
    """Cards the app has to hear about, by what the log said last of each."""
    return {n: why for n, why in {c.photo_id: c.why for c in rig.log if c.photo_id}.items() if why}


def in_check_me_unknown(rig):
    """Cards in check me that the app thinks are somewhere else."""
    return {n for n in rig.hw.bins[CHECK_ME] if wants(rig)[n] != CHECK_ME and n in rig.brain.asked}


def test_check_me_moves_on_when_it_is_full_too(small_bins):
    rig = Rig([[0] * 15, [0] * 15], names=2).run()
    assert rig.control.state is State.FINISHED
    assert len(rig.hw.bins[CHECK_ME]) == 20 and len(rig.hw.bins[3]) == 10


def test_the_sensor_alone_stops_a_bin_that_fills_early(small_bins):
    rig = Rig([[1] * 30, []], names=2)
    rig.hw.level = 8  # curled cards take more room than the count expects
    rig.run()
    assert rig.control.state is State.FINISHED and rig.paused == []
    assert max(len(b) for b in rig.hw.bins.values()) <= 8 + rig.sorter._s.covered_stops


def test_the_count_alone_stops_a_bin_whose_sensor_sees_nothing(small_bins):
    rig = Rig([[1] * 60, []], names=2)
    rig.hw.dead.add("level stuck")
    rig.run()
    assert rig.control.state is State.FINISHED and rig.hw.fullest == 20


def test_a_card_standing_up_is_reported():
    rig = Rig([[1] * 30, []], names=2)
    rig.hw.standing.add(1)
    rig.run()
    assert any("Bin 1 looks full after only" in t for t, _ in rig.told)
    assert rig.control.state is State.FINISHED


def test_taking_a_bin_out_stops_everything_and_nothing_falls_in_the_hole():
    rig = Rig([[1, 2] * 20, [1, 2] * 20], names=2)

    def script(now):
        if 50 < now < 50.02:
            rig.empty_and_resume(1)
        rig._script(now)

    rig.hw.script = script
    rig.control.resume()
    rig.sorter.run()
    assert rig.control.state is State.STOPPED and "Bin 1 is out" in rig.control.reason
    rig.carry_on()
    assert rig.control.state is State.FINISHED and rig.hw.harm == []
    assert all(right(rig, name, number) for name, number in rig.landed().items())
    assert len(rig.landed()) + len(rig.taken) == 80
    assert rig.sorter.bins.bins[1].ask  # it wasn't full, so the screen asks


def test_pausing_first_keeps_every_card_out_of_check_me():
    rig = Rig([[1, 2] * 20, [1, 2] * 20], names=2, person=lambda r: r.empty_and_resume(1))

    def script(now):
        if 50 < now < 50.02:
            rig.control.ask_pause()
        rig._script(now)

    rig.hw.script = script
    rig.run()
    assert rig.paused == ["Paused."] and rig.control.state is State.FINISHED and rig.hw.harm == []
    assert rig.taken and not rig.hw.bins.get(CHECK_ME)
    assert len(rig.landed()) + len(rig.taken) == 80
    assert not any("is out" in t for t, _ in rig.told)  # whoever paused it is standing there


def test_the_ring_waits_for_a_card_in_the_rollers():
    rig = Rig([[1] * 20, [2] * 20])
    rig.hw.will_jam.add(1)
    rig.run()
    assert "stuck in the rollers of feeder 2" in rig.control.reason
    rig.run()  # Resume without taking it out
    assert "stuck in the rollers of feeder 2" in rig.control.reason
    assert rig.hw.harm == []


@pytest.mark.parametrize("sensor, why", [
    ("suction", "card sensor"), ("tray", "looks into the trays"), ("level", "sensor of"), ("switch", "switch of"),
])
def test_a_silent_sensor_stops_it(sensor, why):
    rig = Rig([[1] * 20, [2] * 20])
    script = rig.hw.script

    def kill(now):
        if now > 30:
            rig.hw.dead.add(sensor)
        script(now)

    rig.hw.script = kill
    rig.run()
    assert rig.control.state is State.STOPPED and why in rig.control.reason
    assert rig.hw.halted
    assert any(urgent and why in text for text, urgent in rig.told)


def test_a_tray_that_does_not_open_never_gets_a_second_card():
    rig = Rig([[1] * 30, [2] * 30])
    rig.hw.sticky[3] = 1
    rig.run()
    assert rig.control.state is State.FINISHED
    assert rig.hw.harm == []
    landed, want = rig.landed(), wants(rig)
    assert set(landed) == set(want)
    assert all(right(rig, n, b) for n, b in landed.items())
    (late,) = in_check_me_unknown(rig)
    assert misplaced(rig) == {late: "stuck"}


def test_a_tray_that_keeps_sticking_asks_for_help():
    def person(rig):
        rig.hw.sticky.clear()
        rig.control.resume()

    rig = Rig([[1] * 60, [2] * 60], person=person)
    rig.hw.sticky[3] = 50
    rig.run()
    assert "doesn't open well" in rig.paused[0]
    assert rig.control.state is State.FINISHED and rig.hw.harm == []


@pytest.mark.parametrize("when", [1.0, 14.0, 20.3, 22.7, 31.1])
def test_after_a_stop_it_clears_the_trays_before_it_goes_on(when):
    rig = Rig([[1, 2, 3] * 10, [4, 5] * 15])
    script = rig.hw.script

    def press(now):
        if when <= now < when + 0.02:
            rig.hw.powered = False
        script(now)

    rig.hw.script = press
    rig.run()
    assert rig.control.state is State.STOPPED and "red button" in rig.control.reason
    rig.hw.script, rig.hw.powered = script, True
    before = rig.hw.now()
    rig.sorter.run()
    assert rig.hw.now() == before  # only Resume starts it
    rig.run()
    assert rig.control.state is State.FINISHED and rig.hw.harm == []
    landed, want = rig.landed(), wants(rig)
    assert set(landed) == set(want)
    assert all(right(rig, n, b) for n, b in landed.items())
    assert set(misplaced(rig)) == in_check_me_unknown(rig) and set(misplaced(rig).values()) <= {"stopped"}


def test_losing_the_app_waits_with_every_card_in_its_tray():
    def person(rig):
        rig.brain.offline = False
        rig.control.resume()

    rig = Rig([[1, 2] * 10, [3, 4] * 10], person=person)
    script = rig.hw.script

    def cut(now):
        if 20 < now < 20.02:
            rig.brain.offline = True
        script(now)

    rig.hw.script = cut
    rig.run()
    assert "Lost touch" in rig.paused[0]
    assert rig.landed() == wants(rig)


def test_a_slow_app_means_another_round_and_then_check_me():
    rig = Rig([[1, 2, 3], []], think_time=6).run()
    assert rig.landed() == wants(rig)
    rig = Rig([[1, 2, 3], []], think_time=60, person=lambda r: r.control.resume()).run()
    assert set(rig.landed()) == set(wants(rig)) and "too slow" in rig.paused[0]
    assert misplaced(rig) == dict.fromkeys(rig.hw.bins[CHECK_ME], "late")
    assert set(rig.landed().values()) == {CHECK_ME}


def test_a_blind_camera_asks_for_help_and_sorts_nothing_on_a_guess():
    def person(rig):
        rig.control.resume()

    rig = Rig([[1] * 6, [2] * 6], person=person)
    rig.hw.camera_sees = False
    rig.run()
    assert "camera sees no cards" in rig.paused[0]
    assert set(rig.landed().values()) == {CHECK_ME}


def test_one_empty_feeder_does_not_stop_the_other():
    rig = Rig([[1] * 3, [2] * 40]).run()
    assert rig.paused == [] and rig.control.state is State.FINISHED
    assert ("Feeder 1 is empty. The others keep going.", False) in rig.told


def test_a_refilled_feeder_joins_in_again():
    rig = Rig([[1] * 3, [2] * 60])
    script, extra = rig.hw.script, [SimCard(f"x{i}", 3) for i in range(5)]

    def refill(now):
        if 40 < now < 40.02 and extra:
            rig.brain._bins.update({c.name: c.bin for c in extra})
            rig.hw.piles[0] += extra
            extra.clear()
            rig.sorter.ask("refilled", 0)
        script(now)

    rig.hw.script = refill
    rig.run()
    assert len(rig.hw.bins[3]) == 5 and rig.control.state is State.FINISHED


W10 = [18, 14, 12, 11, 10, 9, 8, 7, 6, 5]


def by_type(feeders, cards, seed=3, trouble=0.05, **kw):
    """Ten piles, some much bigger than others, with missed picks and a few doubles."""
    rng = random.Random(seed)
    return Rig(
        [
            [
                SimCard(
                    f"f{i}c{k}", 0 if rng.random() < 0.04 else rng.choices(range(1, 11), W10)[0],
                    clings=rng.random() < trouble / 3, slips=rng.random() < trouble,
                )
                for k in range(cards // len(feeders))
            ]
            for i in range(len(feeders))
        ],
        names=10, feeders=feeders, person=lambda r: r.control.resume(), **kw,
    )


@pytest.mark.parametrize("speed", ["careful", "quick", "full"])
@pytest.mark.parametrize("seed", range(4))
def test_busy_piles_get_a_second_bin_and_every_card_is_still_right(speed, seed):
    rig = by_type((0, 5, 10, 15), 600, seed, speed=speed).run()
    assert rig.control.state is State.FINISHED and rig.hw.harm == []
    landed = rig.landed()
    assert set(landed) == set(wants(rig))
    # A card that clings to another goes to check me with it, so nothing may be with the wrong pile.
    assert all(right(rig, name, number) for name, number in landed.items())
    twice = [p for p in range(1, 11) if sum(b.pile == p for b in rig.sorter.bins.bins.values()) > 1]
    assert 6 <= len(twice) <= 8  # nine spare bins, and one stays free for whatever overflows


def test_a_spare_bin_goes_to_the_pile_it_helps_most_and_only_when_it_is_known():
    far = {1: 8.0, 2: 8.0, 3: 2.0, 4: 6.0}
    bins, _ = make(piles=2, share_after=10, ride=lambda s: min(far[n] for n in s))
    fill(bins, bins.bin_for(2), 7)
    fill(bins, bins.bin_for(1), 2)
    bins.share_out()
    assert bins.bins[3].pile is None
    fill(bins, 2, 1)
    bins.share_out()
    assert bins.bins[3].pile == 2 and bins.bins[4].pile is None
    assert bins.takes(2, 2) and bins.takes(3, 2) and not bins.takes(3, 1)
    fill(bins, 2, 2)
    assert not bins.takes(2, 2) and bins.takes(3, 2) and bins.bin_for(2) == 3


def test_toploaders_never_go_at_full_speed():
    with pytest.raises(ValueError, match="too heavy"):
        RingSettings(kind="toploader", speed="full").check()


def test_it_has_not_become_slower():
    for feeders, speed, at_least in (((0,), "careful", 1900), ((0, 10), "careful", 2700), ((0, 5, 10, 15), "full", 4900)):
        rig = by_type(feeders, 1200, speed=speed).run()
        assert rig.hw.harm == []
        rate = 1200 / rig.hw.now() * 3600
        assert rate > at_least, (feeders, rate)


def test_feeders_only_fit_where_they_can():
    with pytest.raises(ValueError, match="only fit"):
        RingSettings(feeders=(1,)).check()


# -- the bins by themselves ------------------------------------------------------


def make(piles=2, numbers=5, limit=10, **kw):
    told = []
    return Bins(list(range(numbers)), [f"p{i}" for i in range(1, piles + 1)], limit, tell=told.append, **kw), told


def fill(bins, number, cards):
    for _ in range(cards):
        bins.dropped(number)


def test_a_full_bin_that_comes_back_empty_stays_with_its_pile():
    bins, _ = make()
    fill(bins, bins.bin_for(1), 10)
    assert bins.bin_for(1) == 3
    bins.present(1, False, False, 0)
    bins.present(1, True, False, 1)
    assert not bins.bins[1].there  # a hand may still be on it
    bins.present(1, True, False, 2)
    assert (bins.bins[1].count, bins.bins[1].full, bins.bins[1].pile) == (0, False, 1)
    fill(bins, 3, 10)
    assert bins.bin_for(1) == 1


def test_a_full_bin_that_comes_back_full_is_still_full():
    bins, _ = make()
    fill(bins, bins.bin_for(1), 10)
    bins.present(1, False, False, 0)
    bins.present(1, True, True, 1)
    bins.present(1, True, True, 2)
    assert bins.bins[1].full


def test_no_other_pile_gets_a_bin_nobody_said_was_emptied():
    bins, _ = make(piles=3, numbers=4)
    for pile in (1, 2, 3):
        fill(bins, bins.bin_for(pile), 4)
    fill(bins, 1, 6)
    assert bins.bin_for(1) is Nowhere.NO_BIN
    bins.present(2, False, False, 0)
    assert bins.bin_for(2) is Nowhere.OUT
    bins.present(2, True, False, 1)
    bins.present(2, True, False, 2)
    assert bins.bins[2].ask and bins.bin_for(1) is Nowhere.NO_BIN
    assert bins.emptied(2, covered=False)
    assert bins.bin_for(1) == 2


def test_emptied_is_not_believed_when_the_sensor_still_sees_cards():
    bins, _ = make()
    fill(bins, bins.bin_for(1), 10)
    assert not bins.emptied(1, covered=True)
    assert bins.bins[1].full


def test_one_falling_card_does_not_make_a_bin_full():
    bins, _ = make()
    bins.sense(1, True)
    bins.sense(1, False)
    bins.sense(1, True)
    bins.sense(1, True)
    assert not bins.bins[1].full
    bins.sense(1, True)
    assert bins.bins[1].full


def test_a_feeder_that_keeps_missing_is_left_out_and_asked_about_at_the_end():
    piles = [[SimCard("bad", 1, slips=8), SimCard("next", 2)], [2] * 30]
    rig = Rig(piles, person=lambda r: r.control.resume()).run()
    assert rig.control.state is State.FINISHED and rig.hw.harm == []
    assert any("Feeder 1 can't pick up a card. The others keep going." in t and urgent for t, urgent in rig.told)
    assert ["Feeder 1 still has cards" in p for p in rig.paused] == [True]
    assert rig.landed() == wants(rig)


def test_a_few_misses_in_a_row_need_nobody():
    rig = Rig([[SimCard("bad", 1, slips=5)], [2] * 5]).run()
    assert rig.control.state is State.FINISHED and rig.paused == []


def test_one_answer_that_never_comes_costs_one_card_and_no_stop():
    rig = Rig([[1] * 12, [2] * 12])
    ask, n = rig.brain.ask, []

    def forgets_one(photo, *whose):
        question = ask(photo)
        n.append(1)
        if len(n) == 5:
            question._ready = 1e9
        return question

    rig.brain.ask = forgets_one
    rig.run()
    assert rig.control.state is State.FINISHED and rig.paused == []
    assert sum(b == CHECK_ME for b in rig.landed().values()) == 1


def test_an_app_that_stays_too_slow_asks_for_help():
    rig = Rig([[1] * 6, [2] * 6], think_time=60, person=lambda r: r.control.resume()).run()
    assert "card app is too slow" in rig.paused[0]


def test_two_cards_nobody_notices_are_the_known_gap():
    """Without a sensor for it both land in one bin, and nothing says so. This is why it needs one."""
    rig = Rig([[SimCard("top", 1, clings=True), SimCard("under", 2)], []])
    rig.hw.sees_two = False
    landed = rig.run().landed()
    assert landed["top"] == landed["under"] != CHECK_ME and rig.paused == []


def test_the_bin_numbers_match_the_printed_plates():
    """The plates are drawn in the model's ring.asm, from place 0 round to 19."""
    plates = [16, 1, 2, 3, 4, 17, 5, 6, 7, 8, 18, 9, 10, 11, 12, 19, 13, 14, 15, CHECK_ME]
    assert RingSettings().place_of == {number: place for place, number in enumerate(plates)}


def test_cameras_can_sit_somewhere_else_but_never_over_a_feeder():
    settings = RingSettings(feeders=(0, 10), cameras=(2, 12))
    settings.check()
    assert settings.camera_places == (2, 12)
    assert RingSettings(feeders=(0, 10)).camera_places == (1, 11)
    for wrong in ((0,), ()):
        with pytest.raises(ValueError):
            RingSettings(feeders=(0, 10), cameras=wrong).check()
