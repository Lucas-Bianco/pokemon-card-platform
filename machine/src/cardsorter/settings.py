"""Sizes, speeds and limits. Lengths in mm, times in seconds, weights in grams, angles in degrees.

They come from the 3D design, not from a real machine. Measure yours and correct them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

CHECK_ME = 0


@dataclass(frozen=True)
class CardKind:
    """What one card of this kind looks like to the sensors."""

    weight: float
    thickness: float
    #: Cards a bin takes before somebody has to empty it.
    arm_bin_full: int
    belt_bin_full: int
    #: The tray ring's bins are 250 mm deep. This is three quarters of that.
    ring_bin_full: int


KINDS = {
    "raw": CardKind(weight=1.8, thickness=0.312, arm_bin_full=100, belt_bin_full=25, ring_bin_full=600),
    "sleeved": CardKind(weight=2.4, thickness=0.396, arm_bin_full=60, belt_bin_full=15, ring_bin_full=470),
    "toploader": CardKind(weight=11.0, thickness=1.45, arm_bin_full=20, belt_bin_full=10, ring_bin_full=130),
}


@dataclass(frozen=True)
class ArmSettings:
    kind: str = "raw"
    #: Where the arm points for each place.
    hopper_at: float = -180.0
    bins_at: dict[int, float] = field(
        default_factory=lambda: {
            CHECK_ME: -135.0, 1: -90.0, 2: -45.0, 3: -315.0, 4: -270.0, 5: -225.0,
        }
    )
    #: The arm may only turn at this height or above.
    travel_height: float = 68.0
    #: Where the cup should meet the top card. The feed lift keeps the pile there.
    pick_height: float = 55.3
    #: Slow down this far above the pile, then feel for it.
    feel_from: float = 4.0
    #: Height for laying a card in an empty bin.
    place_height: float = 0.0
    lift_off: float = 13.0
    feed_top: float = 60.0
    #: Largest single step of the feed lift during a run.
    feed_step: float = 3.0

    suction_grip: float = -12.0
    suction_too_strong: float = -30.0
    suction_time: float = 0.6
    release_time: float = 0.12
    settle_time: float = 0.15
    picks_before_help: int = 3
    #: Weight change on the tray, while it lifts, that means something is in the way.
    feed_weight_change: float = 50.0
    tray_empty_below: float = 0.9
    answer_time: float = 4.0
    move_time_limit: float = 8.0

    @property
    def card(self) -> CardKind:
        return KINDS[self.kind]


@dataclass(frozen=True)
class BeltSettings:
    kind: str = "raw"
    #: Center of each pusher, measured along the belt from where a card lands. Whole steps of `pitch`,
    #: so that every stop has a card at each of them and one stop does for all.
    bays: tuple[float, ...] = (280.0, 420.0, 560.0, 700.0, 840.0)
    end: float = 980.0
    belt_speed: float = 300.0
    belt_accel: float = 1500.0
    #: Long edge of the card lies along the belt.
    card_length: float = 88.0
    pusher_length: float = 42.0
    clearance: float = 5.0
    #: From one card's center to the next. A pusher has to fit in between, see `check`.
    pitch: float = 140.0
    #: How far off a pusher's center a card may be when it is pushed.
    push_tolerance: float = 2.0
    push_time: float = 0.35

    #: How far the rolls turn to bring one card out, and to finish one that stuck.
    feed_length: float = 120.0
    nudge_length: float = 30.0
    nudges: int = 2
    settle_time: float = 0.1
    feeds_before_help: int = 3
    card_seen: float = 0.5
    two_cards: float = 1.6
    nip_range: tuple[float, float] = (-0.2, 5.0)

    #: How low the pile may sink under the pick rolls before the lift goes up.
    pile_low: float = -1.5
    #: With the lift down, a nearly empty hopper reads as far below the rolls as the lift is long.
    pile_range: tuple[float, float] = (-65.0, 5.0)
    lift_step: float = 1.0
    lift_top: float = 56.0

    answer_time: float = 4.0
    move_time_limit: float = 12.0

    @property
    def card(self) -> CardKind:
        return KINDS[self.kind]

    @property
    def clear_of_pusher(self) -> float:
        """A card this far from a pusher's center cannot be touched by it."""
        return (self.card_length + self.pusher_length) / 2 + self.clearance

    def check(self) -> None:
        if self.pitch < 2 * self.clear_of_pusher:
            raise ValueError("cards would be too close together for a pusher to cross between them")
        if self.card_length > self.pitch:
            raise ValueError("two stuck cards would need more than two steps of room")
        if self.bays[0] - self.clear_of_pusher <= 0:
            raise ValueError("the first pusher reaches the place where cards land")
        if list(self.bays) != sorted(self.bays) or self.end <= self.bays[-1]:
            raise ValueError("pushers must be in order, and before the end of the belt")

    def bay_of(self, bin_number: int) -> tuple[int, int]:
        """The pusher for a bin, and the side (0 or 1) it pushes the card to."""
        return (bin_number - 1) // 2, (bin_number - 1) % 2

    @property
    def bins(self) -> int:
        return 2 * len(self.bays)

    @property
    def hopper_holds(self) -> int:
        """More cards than this and the lift ends before the pile does."""
        return int((self.lift_top + self.pile_low) / self.card.thickness)


#: Seconds for one step of the ring, and for a card to drop clear of its tray. Start with the first and
#: go up only when a film of that kind of card shows that nothing slides, hangs or bends.
SPEEDS = {"careful": (0.61, 0.45), "quick": (0.45, 0.45), "full": (0.38, 0.35)}


@dataclass(frozen=True)
class RingSettings:
    """Trays on a ring that moves one place at a time, over bins that stand still."""

    kind: str = "raw"
    places: int = 20
    #: Where feeders are fitted. Four fit; the machine starts with two.
    feeders: tuple[int, ...] = (0, 10)
    #: Bins behind these places are awkward to reach, fitted or not. They get the last numbers.
    feeder_places: tuple[int, ...] = (0, 5, 10, 15)
    check_place: int = 19
    #: Where cameras look into the trays. None is one behind every feeder.
    cameras: tuple[int, ...] | None = None

    #: The place in front of the screen. The picture on it is turned to match.
    front_place: float = 12.0
    #: Cards a bin takes. None is what the card kind says.
    bin_holds: int | None = None

    speed: str = "careful"
    #: Cards sorted before spare bins are shared out, and how many stay free for a pile that overflows.
    share_after: int = 40
    keep_free: int = 1
    load_time: float = 0.27
    settle_time: float = 0.05
    #: A loaded card has to be out of the rollers by then.
    leave_time_limit: float = 1.0
    clear_time: float = 0.05
    #: Tries before a feeder is left out. At 5% misses three in a row happen every few thousand cards.
    misses_before_help: int = 6
    #: Photos in a row without a card, or without an answer in time, before it asks for help.
    blind_before_help: int = 3
    late_before_help: int = 3
    #: Stops in a row a bin's sensor must be covered. A falling card covers it for one.
    covered_stops: int = 3
    #: A bin has to be back this long before it counts.
    back_for: float = 0.5
    #: Send cards without a bin to "check me" instead of stopping.
    spill: bool = False

    answer_time: float = 8.0
    move_time_limit: float = 5.0
    pick_time_limit: float = 10.0

    @property
    def card(self) -> CardKind:
        return KINDS[self.kind]

    @property
    def bin_full(self) -> int:
        return self.bin_holds or self.card.ring_bin_full

    @property
    def go_on_with(self) -> int:
        """With this many cards on the ring it no longer waits for a feeder. Found by simulation."""
        return {1: 99, 2: 8}.get(len(self.feeders), 5)

    @property
    def step_time(self) -> float:
        return SPEEDS[self.speed][0]

    @property
    def drop_time(self) -> float:
        return SPEEDS[self.speed][1]

    @property
    def camera_places(self) -> tuple[int, ...]:
        if self.cameras is not None:
            return self.cameras
        return tuple((f + 1) % self.places for f in self.feeders)

    def ride(self, bins: set[int]) -> float:
        """Steps from a feeder to the first of these bins, on average. The answer to a photo takes until
        one place past the camera, so a bin before that means another round."""
        at = [self.place_of[n] for n in bins]
        far = []
        for f in self.feeders:
            known = min((c - f) % self.places for c in self.camera_places) + 1
            far.append(min((p - f - known) % self.places for p in at) + known)
        return sum(far) / len(far)

    @property
    def place_of(self) -> dict[int, int]:
        """Bin number to place on the ring. The easy ones to reach come first."""
        rest = [p for p in range(self.places) if p != self.check_place]
        rest.sort(key=lambda p: (p in self.feeder_places, p))
        return {CHECK_ME: self.check_place} | {n: p for n, p in enumerate(rest, start=1)}

    def check(self) -> None:
        if self.speed not in SPEEDS:
            raise ValueError("no such speed")
        if self.kind == "toploader" and self.speed == "full":
            raise ValueError("toploaders are too heavy for full speed")
        if not self.feeders or not set(self.feeders) <= set(self.feeder_places):
            raise ValueError("feeders only fit at the feeder places")
        if not self.camera_places or set(self.camera_places) & set(self.feeders):
            raise ValueError("a camera can't be over a feeder, and there has to be one")
        if self.check_place in self.feeder_places:
            raise ValueError("check me would be behind a feeder")
