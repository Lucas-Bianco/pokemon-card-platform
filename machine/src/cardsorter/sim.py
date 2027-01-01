"""A pretend machine. It keeps its own truth about where every card is.

The sorting code only sees what the real sensors would show. `harm` lists everything that could have
hurt a card or the machine, such as a pusher touching a card it wasn't aimed at.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cardsorter.brain import Answer
from cardsorter.hardware import Pick
from cardsorter.settings import CHECK_ME, ArmSettings, BeltSettings, RingSettings


@dataclass
class SimCard:
    name: str
    #: Where the pretend app sends it.
    bin: int
    #: Clings to the card under it.
    clings: bool = False
    #: Needs an extra push from the rolls.
    #: Times it slips off before it comes up. True is once.
    slips: int = 0


class SimQuestion:
    def __init__(self, brain: SimBrain, photo_id: str, answer: Answer) -> None:
        self.photo_id, self._answer, self._brain = photo_id, answer, brain
        self.again()

    def answer(self) -> Answer | None:
        if self.lost() or self._brain.clock.now() < self._ready:
            return None
        return self._answer

    def lost(self) -> bool:
        return self._brain.offline

    def again(self) -> None:
        self._ready = self._brain.clock.now() + self._brain.think_time


class SimBrain:
    def __init__(self, clock: SimMachine, cards: list[SimCard], think_time: float = 0.6) -> None:
        self.clock, self.think_time, self.offline = clock, think_time, False
        self._bins = {c.name: c.bin for c in cards}
        self.asked: list[str] = []

    def ask(self, photo: bytes, camera: int = 0, tray: int = 0) -> SimQuestion:
        name = photo.decode()
        self.asked.append(name)
        answer = Answer(self._bins[name]) if name else Answer(CHECK_ME, empty=True)
        return SimQuestion(self, name, answer)


@dataclass
class SimMachine:
    cards: list[SimCard]
    harm: list[str] = field(default_factory=list)
    bins: dict[int, list[str]] = field(default_factory=dict)
    powered: bool = True
    halted: list[str] = field(default_factory=list)
    #: Called with the time on every tick, to press buttons or break things.
    script: object = None

    def __post_init__(self) -> None:
        self._now = self._until = self._last_alive = 0.0

    def now(self) -> float:
        return self._now

    def sleep(self, seconds: float) -> None:
        self._now += seconds
        if self.script:
            self.script(self._now)

    def busy(self) -> bool:
        return self._now < self._until

    def _takes(self, seconds: float) -> None:
        if not self.powered:
            self.harm.append("moved without power")
        self._until = max(self._until, self._now + seconds)

    def power(self) -> bool:
        return self.powered

    def alive(self) -> None:
        self._last_alive = self._now

    def halt(self, reason: str) -> None:
        self.halted.append(reason)
        self._until = self._now

    def rest(self) -> None:
        pass

    def _drop(self, number: int, names: list[str]) -> None:
        self.bins.setdefault(number, []).extend(names)


class SimArm(SimMachine):
    """`cards[0]` is on top."""

    def __init__(self, cards: list[SimCard], settings: ArmSettings | None = None) -> None:
        super().__init__(list(cards))
        self.s = settings or ArmSettings()
        self.swing, self.lift, self.feed = 0.0, 68.0, 0.0
        self.held: list[SimCard] = []
        self.sucking = False
        self._sucking_since = 0.0
        self._touched: float | None = None
        self.floor = self.s.pick_height - len(cards) * self.s.card.thickness
        self.pressure_is = -20.0
        self.extra_weight = 0.0
        self.scale_works = True
        self.weak_picks = 0

    def start_home(self) -> None:
        self._release()
        self.swing, self.lift, self.feed = 0.0, 68.0, 0.0
        self._takes(3.0)

    def start_move(self, *, swing=None, lift=None, feed=None) -> None:
        time = 0.05
        if swing is not None and swing != self.swing:
            if min(self.lift, self.lift if lift is None else lift) < self.s.travel_height:
                self.harm.append("turned while down")
            time = max(time, abs(swing - self.swing) / 300 + 0.2)
            self.swing = swing
        if lift is not None:
            time = max(time, abs(lift - self.lift) / 120 + 0.08)
            self.lift = lift
        if feed is not None:
            time = max(time, abs(feed - self.feed) / 8 + 0.05)
            self.feed = feed
        self._takes(time)

    @property
    def _top(self) -> float:
        return self.floor + self.feed + len(self.cards) * self.s.card.thickness

    def start_feel(self) -> None:
        self._touched = self._top if self.swing == self.s.hopper_at else None
        if self._touched is not None:
            if self._touched > self.lift + 1e-6:
                self.harm.append("pressed into the pile")
            self._takes(abs(self.lift - self._touched) / 20 + 0.05)
            self.lift = self._touched
        else:
            self.lift = 0.0

    def felt(self) -> float | None:
        return self._touched

    def suction(self, on: bool) -> None:
        if on and not self.sucking and self.cards and self.lift == self._touched:
            if self.weak_picks > 0:
                self.weak_picks -= 1
            else:
                take = 2 if self.cards[0].clings and len(self.cards) > 1 else 1
                self.held, self.cards = self.cards[:take], self.cards[take:]
        if not on:
            self._release()
        self.sucking, self._sucking_since = on, self._now

    def _release(self) -> None:
        names = [c.name for c in self.held]
        if not names:
            return
        if self.swing == self.s.hopper_at:
            self.cards = self.held + self.cards
        else:
            number = next((b for b, at in self.s.bins_at.items() if at == self.swing), None)
            if number is None:
                self.harm.append("dropped a card outside the bins")
            else:
                self._drop(number, names)
        self.held = []

    def pressure(self) -> float | None:
        if self.held and self.sucking and self._now - self._sucking_since > 0.1:
            return self.pressure_is
        return 0.0

    def weight(self) -> float | None:
        if not self.scale_works:
            return None
        on_tray = len(self.cards)
        if self.lift == self._touched:
            on_tray += len(self.held)
        return on_tray * self.s.card.weight + self.extra_weight

    def photo(self) -> bytes:
        if self.swing == self.s.hopper_at:
            self.harm.append("the arm was in the picture")
        return (self.cards[0].name if self.cards else "").encode()


class SimBelt(SimMachine):
    def __init__(self, cards: list[SimCard], settings: BeltSettings | None = None) -> None:
        super().__init__(list(cards))
        self.s = settings or BeltSettings()
        self.on_belt: list[tuple[list[str], float]] = []
        self.sides = [0] * len(self.s.bays)
        self.lift = 0.0
        self._loaded = len(cards)
        self._roll: tuple[float, float, float] | None = None
        self._out = 0.0
        self._belt_until = self._push_until = 0.0
        self.nip_works = True
        self.camera_sees = True

    def start_home(self) -> None:
        self.lift = 0.0
        self._loaded = len(self.cards)  # The pile rests on the lift, which is now down.
        self._takes(2.0)

    def load(self, cards: list[SimCard]) -> None:
        if self.lift:
            self.harm.append("loaded while the lift was up")
        self.cards += cards
        self._loaded = len(self.cards)

    def start_belt(self, distance: float) -> None:
        if self._now < self._push_until:
            self.harm.append("the belt moved during a push")
        if self.nip_reading() > 0.01:
            self.harm.append("the belt pulled on a card still in the rolls")
        self._takes(distance / self.s.belt_speed + self.s.belt_speed / self.s.belt_accel)
        self._belt_until = self._until
        moved = [(names, at + distance) for names, at in self.on_belt]
        for names, at in moved:
            if at >= self.s.end - 0.01:
                self._drop(CHECK_ME, names)
        self.on_belt = [(n, at) for n, at in moved if at < self.s.end - 0.01]

    # A card is under the sensor from 15 to 105 mm of roll travel. Then it lies on the belt.
    def _needs(self) -> float:
        return 125.0 if self.cards and self.cards[0].slips else 105.0

    def start_rolls(self, distance: float) -> None:
        time = distance / 260 + 0.05
        self._takes(time)
        self._roll = (self._now, time, distance)

    def _settle_rolls(self) -> None:
        if self._roll and self._now >= self._roll[0] + self._roll[1]:
            if self.cards:
                self._out += self._roll[2]
                if self._out >= self._needs():
                    take = 2 if self.cards[0].clings and len(self.cards) > 1 else 1
                    names = [c.name for c in self.cards[:take]]
                    if any(at < 98 for _, at in self.on_belt):
                        self.harm.append("a card landed on another")
                    if self._now < self._belt_until:
                        self.harm.append("a card landed on a moving belt")
                    self.on_belt.append((names, 0.0))
                    self.cards = self.cards[take:]
                    self._out = 0.0
            self._roll = None

    def busy(self) -> bool:
        self._settle_rolls()
        return super().busy()

    def nip_reading(self) -> float:
        self._settle_rolls()
        out = self._out
        if self._roll:
            out += self._roll[2] * min(1.0, (self._now - self._roll[0]) / self._roll[1])
        if self.cards and 15 <= out < self._needs():
            cards = 2 if self.cards[0].clings and len(self.cards) > 1 else 1
            return cards * self.s.card.thickness
        return 0.0

    def nip(self) -> float | None:
        return self.nip_reading() if self.nip_works else None

    def pile(self) -> float | None:
        if not self.cards:
            return -20.0
        return self.lift - (self._loaded - len(self.cards)) * self.s.card.thickness

    def start_lift(self, height: float) -> None:
        if not 0 <= height <= self.s.lift_top:
            self.harm.append("the lift went past its end")
        self._takes(abs(height - self.lift) / 8 + 0.05)
        self.lift = height

    def start_pusher(self, bay: int, side: int) -> None:
        if self._now < self._belt_until:
            self.harm.append("a pusher moved while the belt ran")
        if self.sides[bay] == side:
            return
        self.sides[bay] = side
        self._takes(0.3)
        self._push_until = self._until
        reach = (self.s.card_length + self.s.pusher_length) / 2
        stay = []
        for names, at in self.on_belt:
            off = abs(at - self.s.bays[bay])
            if off >= reach + (self.s.card_length if len(names) > 1 else 0):
                stay.append((names, at))
            elif off <= 5 and len(names) == 1:
                self._drop(2 * bay + side + 1, names)
            else:
                self.harm.append(f"pusher {bay + 1} hit {names}")
                stay.append((names, at))
        self.on_belt = stay

    def photo(self) -> bytes:
        self._settle_rolls()
        here = [names for names, at in self.on_belt if at == 0]
        return (here[0][0] if here and self.camera_sees else "").encode()


class SimRing(SimMachine):
    """`piles[0][0]` is the top card of the first feeder. `bins` goes by bin number, as on the labels."""

    #: A guess, and the one that matters most.
    pick_time = 1.3
    #: Until a loaded card is past the sensor at the rollers.
    leave_time = 0.15
    #: Whether the feeders notice two cards at once. The real sensor for it has not been tested.
    sees_two = True

    def __init__(self, piles: list[list[SimCard]], settings: RingSettings | None = None) -> None:
        super().__init__([c for pile in piles for c in pile])
        self.s = settings or RingSettings()
        self.piles = [list(p) for p in piles]
        self.number_at = {place: n for n, place in self.s.place_of.items()}
        self.trays: list[list[str]] = [[] for _ in range(self.s.places)]
        self.open = [False] * self.s.places
        self.moved = 0
        self.held: dict[int, list[SimCard]] = {}
        self._picks: dict[int, tuple[float, Pick]] = {}
        self._still_until = self._step_until = 0.0
        self.out: set[int] = set()
        self.dead: set[str] = set()
        #: Trays that keep their card this many more times.
        self.sticky: dict[int, int] = {}
        #: Cards a bin really has room for, and how many reach its sensor.
        self.level, self.brim = self.s.bin_full, int(self.s.bin_full * 4 / 3)
        #: Bins whose sensor shows a card that stands up.
        self.standing: set[int] = set()
        #: Feeders whose card stays in the rollers, now or at their next load.
        self.jammed: set[int] = set()
        self.will_jam: set[int] = set()
        self.camera_sees = True
        self.fullest = 0
        self._leaves: dict[int, float] = {}

    def power(self) -> bool:
        return self.powered and not self.out

    def start_home(self) -> None:
        for i, cards in self.held.items():
            self.piles[i] = cards + self.piles[i]
        self.held, self._picks = {}, {}
        # The ring has one mark, so tray 0 ends up at place 0 every time.
        while self.moved % self.s.places:
            self._turn()
        self._takes(2.0)

    def _turn(self) -> None:
        self.moved += 1
        for f in self.s.feeders:
            self.open[self._tray(f)] = False

    def _tray(self, place: int) -> int:
        return (place - self.moved) % self.s.places

    def start_step(self) -> None:
        if self.jammed or any(self._now < t for t in self._leaves.values()):
            self.harm.append("the ring moved with a card in the rollers")
        if self._now < self._still_until - 1e-9:
            self.harm.append("the ring moved while a card was dropping or loading")
        self._turn()
        self._takes(self.s.step_time)
        self._step_until = self._until

    def _still(self, seconds: float) -> None:
        if self._now < self._step_until - 1e-9:
            self.harm.append("a card dropped or loaded while the ring moved")
        self._takes(seconds)
        self._still_until = max(self._still_until, self._now + seconds)

    def start_pick(self, feeder: int) -> None:
        if not self.left(feeder) and not self.dead:
            self.harm.append("a feeder picked while the last card was in its rollers")
        if feeder in self.held:
            self.harm.append("a feeder picked with a card in its hand")
        pile = self.piles[feeder]
        if not pile:
            self._picks[feeder] = (self._now + 0.3, Pick.EMPTY)
            return
        if pile[0].slips:
            pile[0].slips -= 1
            self._picks[feeder] = (self._now + self.pick_time, Pick.MISSED)
            return
        take = 2 if pile[0].clings and len(pile) > 1 else 1
        self.held[feeder], self.piles[feeder] = pile[:take], pile[take:]
        self._picks[feeder] = (self._now + self.pick_time, Pick.TWO if take == 2 and self.sees_two else Pick.ONE)

    def picked(self, feeder: int) -> Pick | None:
        if "suction" in self.dead:
            return None
        ready, said = self._picks[feeder]
        return said if self._now >= ready else Pick.BUSY

    def start_load(self, feeder: int) -> None:
        self._still(0.25)
        self._leaves[feeder] = self._now + self.leave_time
        if feeder in self.will_jam:
            self.jammed.add(feeder)
            return
        cards = [c.name for c in self.held.pop(feeder)]
        place = self.s.feeders[feeder]
        tray = self._tray(place)
        if self.trays[tray]:
            self.harm.append("a card was loaded on top of another")
        if self.open[tray]:
            self.harm.append("a card was loaded in an open tray")
        self.trays[tray] += cards

    def left(self, feeder: int) -> bool | None:
        if "suction" in self.dead:
            return None
        return feeder not in self.jammed and self._now >= self._leaves.get(feeder, 0.0)

    def tray_empty(self, feeder: int) -> bool | None:
        if "tray" in self.dead:
            return None
        return not self.trays[self._tray(self.s.feeders[feeder] - 1)]

    def photo_at(self, camera: int) -> bytes:
        if self._now < self._step_until + 0.04:
            self.harm.append("a photo was taken before the ring stood still")
        names = self.trays[self._tray(self.s.camera_places[camera])]
        return (names[-1] if names and self.camera_sees else "").encode()

    def start_drop(self, place: int) -> None:
        self._still(0.25)
        tray, number = self._tray(place), self.number_at[place]
        if self.sticky.get(tray) and self.trays[tray]:
            self.sticky[tray] -= 1
            return
        self.open[tray] = True
        names, self.trays[tray] = self.trays[tray], []
        if names and number in self.out:
            self.harm.append(f"dropped {names} where no bin was")
        self._drop(number, names)
        self.fullest = max(self.fullest, len(self.bins[number]))
        if len(self.bins[number]) > self.brim:
            self.harm.append(f"bin {number} ran over")

    def bin_covered(self, place: int) -> bool | None:
        if "level" in self.dead:
            return None
        number = self.number_at[place]
        if number in self.out:
            return False
        return number in self.standing or (
            "level stuck" not in self.dead and len(self.bins.get(number, [])) >= self.level
        )

    def bin_there(self, place: int) -> bool | None:
        return None if "switch" in self.dead else self.number_at[place] not in self.out

    # -- what a person does -----------------------------------------------------

    def take_out(self, number: int) -> list[str]:
        self.out.add(number)
        return self.bins.pop(number, [])

    def put_back(self, number: int, emptied: bool = True) -> None:
        if emptied:
            self.bins[number] = []
            self.standing.discard(number)
        self.out.discard(number)
