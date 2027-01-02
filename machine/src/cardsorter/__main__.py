"""Runs the pretend machine. The real one needs its sensors and camera connected first."""

from __future__ import annotations

import argparse
import random
import tempfile
import threading
import time

from cardsorter.arm import ArmSorter
from cardsorter.app import App, CardApp
from cardsorter.belt import BeltSorter
from cardsorter.control import Control, State
from cardsorter.drawn import Pictured, back, card
from cardsorter.looking import EyeBrain
from cardsorter.machine import Machine
from cardsorter.screen import PORT, serve
from cardsorter.settings import CHECK_ME, SPEEDS, RingSettings
from cardsorter.sim import SimArm, SimBelt, SimBrain, SimCard, SimRing
from cardsorter.teach import Taught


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


class LiveRing(SimRing):
    """The pretend ring at the speed of a clock, or `speed` times that."""

    speed = 1.0

    def sleep(self, seconds: float) -> None:
        super().sleep(seconds)
        self._behind = getattr(self, "_behind", 0.0) + seconds / self.speed
        if self._behind > 0.03:
            before = time.monotonic()
            time.sleep(self._behind)
            self._behind -= time.monotonic() - before


class LivePictures(Pictured, LiveRing):
    """Its cameras give drawn pictures, for the lessons and for the sort by which way up."""

    per_mm = 5.0


class NoApp:
    """Stands in for the card app, so that the screen can be tried alone."""

    def setups(self) -> list[dict]:
        return [
            {"id": 1, "name": "By type", "piles": [
                "Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal",
                "Other Pokémon", "Trainers, energy"]},
            {"id": 2, "name": "Keep or bulk", "piles": ["Keep", "Bulk"]},
        ]

    def start(self, setup_id: int) -> int:
        return 1

    def finish(self, run_id: int) -> None:
        pass

    def report(self, status: dict, messages: list[dict], moved: list[dict]) -> dict:
        return {"heard": [m["id"] for m in messages] + [m["photo_id"] for m in moved]}


def screen(args: argparse.Namespace) -> None:
    app: App = CardApp(args.app) if args.app else NoApp()
    rings: list[LiveRing] = []

    def make(settings: RingSettings, run_id: int, piles: list[str]):
        rng = random.Random(args.seed)
        # Mostly one thing, so that bins fill up.
        weights = [0.3, 8] + [1] * (len(piles) - 1)
        loads = [
            [
                SimCard(f"feeder {f + 1} card {i + 1}", rng.choices(range(len(piles) + 1), weights)[0],
                        clings=rng.random() < args.trouble, slips=rng.random() < args.trouble)
                for i in range(args.cards // len(settings.feeders))
            ]
            for f in range(len(settings.feeders))
        ]
        ring = (LiveRing if run_id else LivePictures)(loads, settings)
        ring.speed = args.speed
        rings[:] = [ring]
        if not run_id:
            # Really looks at them: a few drawn cards, turned the way their pile says.
            fronts, other = [card(i) for i in range(12)], back()
            ring.faces = {
                c.name: (other, 0.0) if c.bin == 3 else (fronts[i % 12], 180.0 if c.bin == 2 else 0.0)
                for i, c in enumerate(c for load in loads for c in load)
            }
            return ring, EyeBrain(taught.eyes)
        return ring, SimBrain(ring, [c for load in loads for c in load])

    settings = RingSettings(
        feeders={1: (0,), 2: (0, 10), 3: (0, 5, 10), 4: (0, 5, 10, 15)}[args.feeders],
        bin_holds=args.bin_holds, speed=args.ring,
    )
    taught = Taught(args.taught or tempfile.mkdtemp(prefix="sorter-taught-"), settings, LivePictures.per_mm)

    def lesson_ring(settings: RingSettings) -> LivePictures:
        """Feeder 1 has one card in it, with its back up."""
        ring = LivePictures([[SimCard("back", CHECK_ME)]] + [[] for _ in settings.feeders[1:]], settings)
        ring.speed, ring.faces = args.speed, {"back": (back(), 0.0)}
        return ring

    machine = Machine(
        app, make, settings, emptied=lambda number: rings[0].put_back(number), taught=taught, ring=lesson_ring,
    )

    def report() -> None:
        while True:
            machine.report()
            time.sleep(2)

    threading.Thread(target=machine.work, daemon=True).start()
    threading.Thread(target=report, daemon=True).start()
    server = serve(machine, args.port)
    print(f"Pretend sorter. Its screen: http://localhost:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        machine.close()


def main() -> None:
    parser = argparse.ArgumentParser(prog="cardsorter", description=__doc__)
    parser.add_argument("side", choices=["screen", "arm", "belt"])
    parser.add_argument("--cards", type=int, default=100)
    parser.add_argument("--trouble", type=float, default=0.0, help="share of difficult cards, 0 to 1")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--app", help="screen: the card app's address; made-up sorts without it")
    parser.add_argument("--feeders", type=int, choices=[1, 2, 3, 4], default=2, help="screen only")
    parser.add_argument("--ring", choices=list(SPEEDS), default="careful", help="screen: how fast the ring turns")
    parser.add_argument("--bin-holds", type=int, help="screen: smaller bins, to see them fill")
    parser.add_argument("--speed", type=float, default=1.0, help="screen: how many times real speed")
    parser.add_argument("--taught", help="screen: folder for what the cameras were shown; forgotten without it")
    parser.add_argument("--port", type=int, default=PORT, help="screen only")
    args = parser.parse_args()
    if args.side == "screen":
        return screen(args)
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
