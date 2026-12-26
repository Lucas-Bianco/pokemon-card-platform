"""Runs the pretend machine. The real one needs its sensors and camera connected first."""

from __future__ import annotations

import argparse
import random

from cardsorter.arm import ArmSorter
from cardsorter.belt import BeltSorter
from cardsorter.control import Control, State
from cardsorter.settings import CHECK_ME
from cardsorter.sim import SimArm, SimBelt, SimBrain, SimCard


def pretend(side: str, count: int, seed: int = 1, trouble: float = 0.0) -> dict:
    """Sorts `count` pretend cards. `trouble` is the share that cling together or slip."""
    rng = random.Random(seed)
    bins = 5 if side == "arm" else 10
    cards = [
        SimCard(
            f"card {i + 1}",
            rng.randint(0, bins),
            clings=rng.random() < trouble,
            slips=rng.random() < trouble,
        )
        for i in range(count)
    ]
    machine = (SimArm if side == "arm" else SimBelt)(cards)
    control, helped = Control(), []
    brain = SimBrain(machine, cards)
    sorter = (ArmSorter if side == "arm" else BeltSorter)(machine, brain, control)

    def person(now: float) -> None:
        # Empties bins and presses Resume. The seconds they need count as time.
        if control.state is State.PAUSED:
            helped.append(control.reason)
            control.resume()

    machine.script = person
    while True:
        control.resume()
        sorter.run()
        # A hopper loaded too full takes another round.
        if control.state is not State.FINISHED or not machine.cards:
            break
    meant = {c.name: c.bin for c in cards}
    landed = {name: b for b, names in machine.bins.items() for name in names}
    return {
        "state": control.state.value,
        "reason": control.reason,
        "cards": count,
        "seconds": machine.now(),
        "wrong_bin": [n for n, b in landed.items() if b not in (meant[n], CHECK_ME)],
        "sent_to_check": sum(b == CHECK_ME and meant[n] != CHECK_ME for n, b in landed.items()),
        "missing": sorted(set(meant) - set(landed)),
        "harm": machine.harm,
        "helped": helped,
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="cardsorter", description=__doc__)
    parser.add_argument("side", choices=["arm", "belt"])
    parser.add_argument("--cards", type=int, default=100)
    parser.add_argument("--trouble", type=float, default=0.0, help="share of difficult cards, 0 to 1")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()
    said = pretend(args.side, args.cards, args.seed, args.trouble)
    print(f"Pretend {args.side} side: {said['state']}. {said['reason']}")
    print(f"{said['cards']} cards in {said['seconds']:.0f} s, "
          f"{said['cards'] / said['seconds'] * 3600:.0f} an hour on paper")
    print(f"Wrong bin: {len(said['wrong_bin'])}. Missing: {len(said['missing'])}. "
          f"Sent to Check me to be safe: {said['sent_to_check']}. Needed a person: {len(said['helped'])}")
    for harm in said["harm"][:10]:
        print("HARM:", harm)


if __name__ == "__main__":
    main()
