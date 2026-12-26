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


KINDS = {
    "raw": CardKind(weight=1.8, thickness=0.32, arm_bin_full=100, belt_bin_full=25),
    "sleeved": CardKind(weight=2.4, thickness=0.45, arm_bin_full=60, belt_bin_full=15),
    "toploader": CardKind(weight=11.0, thickness=1.9, arm_bin_full=20, belt_bin_full=10),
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
