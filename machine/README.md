# Card sorter: machine software

Moves the motors of the card sorter and asks the card app where each card goes.
**Not tried on real hardware yet.** It has only run against the pretend machine in `sim.py`.

Try it, with no hardware (from this folder):

    PYTHONPATH=src python -m cardsorter belt --cards 150 --trouble 0.05
    PYTHONPATH=src python -m cardsorter arm --cards 200

Tests: `python -m pytest`. The program itself needs nothing but Python 3.11 or newer.

| File | What it does |
|---|---|
| `settings.py` | Every size, limit and time, for both sides |
| `control.py` | Stopped, paused, running. Only Resume starts it, also after a stop |
| `arm.py` | Suction arm: toploaders and sleeves, one card at a time |
| `belt.py` | Roller feeder, belt and pushers: bulk |
| `brain.py` | Sends the photo to the card app. Anything odd in the answer means "check me" |
| `klipper.py` | Turns moves into Klipper commands |
| `sim.py` | The pretend machine, and a list of anything that would have hurt a card |
| `klipper/*.cfg` | Motor board settings. Check every pin before use |

Before a first real run: sensor and camera drivers, checked pins, half speed, no cards, and someone who
knows wiring to look over the 12 V side. The stop button must cut the motor power itself; this
program is not a safety device.
