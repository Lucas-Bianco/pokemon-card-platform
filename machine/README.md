# Card sorter: machine software

Moves the motors of the card sorter and asks the card app where each card goes.
**Not tried on real hardware yet.** It has only run against the pretend machine in `sim.py`.

The design is the tray ring: feeders lay cards in trays on a ring, and each tray opens above its bin.
`arm.py`, `belt.py` and the files in `klipper/` belong to older designs and will go.

Try the machine's own screen with pretend cards (from this folder), then open http://localhost:8020:

    PYTHONPATH=src python -m cardsorter screen --cards 1200 --bin-holds 30 --speed 8

`--feeders 4 --ring full` shows the fastest setup. The real machine starts at `careful`.

`--app http://127.0.0.1:8000` uses the real card app: its sorts, its status page and its phone alerts. That
starts a real run in the app. The older sides, in numbers only:

    PYTHONPATH=src python -m cardsorter belt --cards 150 --trouble 0.05
    PYTHONPATH=src python -m cardsorter arm --cards 200

Tests: `python -m pytest`. The program itself needs nothing but Python 3.11 or newer.

| File | What it does |
|---|---|
| `settings.py` | Every size, limit and time, for both sides |
| `control.py` | Stopped, paused, running. Only Resume starts it, also after a stop |
| `ring.py` | The tray ring: what happens during each stop |
| `bins.py` | Which bins a pile is in, when a bin is full, and which pile gets a spare one |
| `memory.py` | What lies in the bins, on disk, so that a restart never mixes two piles |
| `machine.py` | Choosing, starting, pausing, ending, and messages for the phone |
| `screen.py`, `screen.html` | The page on the machine's touchscreen, open to that computer only |
| `app.py` | The card app: sorts, runs, status |
| `arm.py` | Suction arm: toploaders and sleeves, one card at a time |
| `belt.py` | Roller feeder, belt and pushers: bulk |
| `brain.py` | Sends the photo to the card app. Anything odd in the answer means "check me" |
| `klipper.py` | Turns moves into Klipper commands |
| `sim.py` | The pretend machine, and a list of anything that would have hurt a card |
| `klipper/*.cfg` | Motor board settings. Check every pin before use |

Known gaps: nothing drives the real ring yet (`RingHardware` is only simulated), and `memory.py` still has to be
passed to `Machine` by the program that does. Two cards lifted exactly on top of each other need a sensor that
hasn't been tested. The simulator notices them unless `SimRing.sees_two` is False.

Before a first real run: sensor and camera drivers, checked pins, half speed, no cards, and someone who
knows wiring to look over the 12 V side. The stop button must cut the motor power itself; this
program is not a safety device.
