# Card sorter: machine software

Moves the motors of the card sorter and asks the card app where each card goes.
**Not tried on real hardware yet.** It has only run against the pretend machine in `sim.py`.

The design is the tray ring: feeders lay cards in trays on a ring, and each tray opens above its bin.
`arm.py`, `belt.py` and the files in `klipper/` belong to older designs and will go.

Try the machine's own screen with pretend cards (from this folder), then open http://localhost:8020:

    PYTHONPATH=src python -m cardsorter screen --cards 1200 --bin-holds 30 --speed 8

`--feeders 4 --ring full` shows the fastest setup. The real machine starts at `careful`.

Before it sorts, it wants the cameras set up: first the empty trays, then a card back. The pretend machine forgets
them when it closes, unless you add `--taught some-folder`. Its "Which way up" sort really looks at drawn cards.

`--app http://127.0.0.1:8000` uses the real card app: its sorts, its status page and its phone alerts. That
starts a real run in the app. The older sides, in numbers only:

    PYTHONPATH=src python -m cardsorter belt --cards 150 --trouble 0.05
    PYTHONPATH=src python -m cardsorter arm --cards 200

Tests: `python -m pytest`. It needs Python 3.11 or newer, NumPy and OpenCV.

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
| `eye.py`, `facing.npz` | Finds the card in a tray photo, cuts it out, and sees which way it lies |
| `teach.py` | Shows the cameras the empty trays and card backs, and keeps that on disk |
| `drawn.py` | Drawn cards and tray photos for the pretend cameras |
| `looking.py` | Joins the eye to the ring: sort by which way up, or send the cut-out card to the app |
| `klipper.py` | Turns moves into Klipper commands |
| `sim.py` | The pretend machine, and a list of anything that would have hurt a card |
| `bench.py`, `pi.py` | Test programs for steps 2 and 2B, and the small boards on the Pi they use |
| `klipper/*.cfg` | Motor board settings. Check every pin before use |

## Bench tests (steps 2 and 2B)

On the sorter's Pi, from this folder. Every result is saved in `sorter-bench` in the home folder, also if it stops early.

    PYTHONPATH=src python3 -m cardsorter.bench tray-teach
    PYTHONPATH=src python3 -m cardsorter.bench tray-open

Run it with `-h` for the full list. Add `--pretend` to try one without hardware. Step 2 needs I2C switched on
(`sudo raspi-config`, Interface Options). Its servo board is on GPIO2 and GPIO3, and the sensor on GPIO17.

Step 2B also needs Klipper on the Pi and on the SKR Pico, with `klipper/bench.cfg` as its settings. Rollers go in
the Y plug, the pump on the heater plug (GPIO23), the valve on the first fan plug (GPIO17 of the board), and the
lever servo's signal on the servo plug (GPIO29). Sensors go to the Pi: rollers GPIO27, pile GPIO22, and the
double-card sensor through the ADS1115, all from 3.3 V.

Klipper waits 0.25 s whenever it starts from rest. So each pick is one script that the board plays by itself. The
real machine has to do the same, or every pick gets slower.

Known gaps: nothing drives the real ring yet (`RingHardware` is only simulated), and `memory.py` and `teach.py`
still have to be passed to `Machine` by the program that does. It also has to give `Taught` the planned number of pixels
per mm (the back of a raw card then measures the real one for each camera, if it is within about 13%), and keep the
exposure of the cameras fixed. Two cards lifted exactly on top of each other need a sensor that
hasn't been tested. The simulator notices them unless `SimRing.sees_two` is False.

Before a first real run: sensor and camera drivers, checked pins, half speed, no cards, and someone who
knows wiring to look over the 12 V side. The stop button must cut the motor power itself; this
program is not a safety device.
