"""Moves the real motors, by telling Klipper what to do.

Klipper is the free firmware that 3D printers use. It runs on the motor board and on the Pi, and
listens on a local socket. The settings for each board are in `machine/klipper/`.
"""

from __future__ import annotations

import itertools
import json
import socket
import threading
import time
from collections.abc import Callable
from typing import Protocol

from cardsorter.hardware import Fault
from cardsorter.settings import ArmSettings, BeltSettings

SOCKET = "/tmp/klippy_uds"
END = b"\x03"
#: One move may take this long. More than `move_time_limit` in the settings.
SLOW_JOB = 15


class Reply:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.error: str | None = None
        self.result: dict = {}


class Link:
    """One connection to Klipper. Give it a connected socket, or let `connect` make one."""

    def __init__(self, sock: socket.socket) -> None:
        self._sock, self._ids = sock, itertools.count(1)
        self._lock = threading.Lock()
        self._waiting: dict[int, Reply] = {}
        self.status: dict[str, dict] = {}
        self.closed = False
        threading.Thread(target=self._read, daemon=True).start()

    @classmethod
    def connect(cls, path: str = SOCKET) -> Link:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.connect(path)
        return cls(sock)

    def ask(self, method: str, **params: object) -> Reply:
        reply = Reply()
        with self._lock:
            number = next(self._ids)
            self._waiting[number] = reply
            message = {"id": number, "method": method, "params": params}
            try:
                self._sock.sendall(json.dumps(message).encode() + END)
            except OSError:
                self._close()
                reply.error = "The link to the motor software broke."
                reply.done.set()
        return reply

    def run(self, script: str) -> Reply:
        return self.ask("gcode/script", script=script)

    def _read(self) -> None:
        left = b""
        while True:
            try:
                data = self._sock.recv(65536)
            except OSError:
                data = b""
            if not data:
                break
            *whole, left = (left + data).split(END)
            for part in whole:
                try:
                    self._got(json.loads(part))
                except ValueError:
                    continue
        with self._lock:
            self._close()

    def _got(self, message: dict) -> None:
        news = (message.get("params") or message.get("result") or {}).get("status")
        if isinstance(news, dict):
            for name, values in news.items():
                self.status.setdefault(name, {}).update(values)
        reply = self._waiting.pop(message.get("id"), None)
        if reply:
            error = message.get("error")
            if error:
                reply.error = str(error.get("message", error) if isinstance(error, dict) else error)
            reply.result = message.get("result") or {}
            reply.done.set()

    def _close(self) -> None:
        self.closed = True
        for reply in self._waiting.values():
            reply.error = "The link to the motor software broke."
            reply.done.set()
        self._waiting.clear()


class ArmSensors(Protocol):
    def pressure(self) -> float | None: ...

    def weight(self) -> float | None: ...

    def photo(self) -> bytes: ...


class BeltSensors(Protocol):
    def nip(self) -> float | None: ...

    def pile(self) -> float | None: ...

    def photo(self) -> bytes: ...


class Pushers(Protocol):
    """The servo board. It must cut a servo's signal once it has arrived."""

    def go(self, bay: int, side: int) -> None: ...

    def off(self) -> None: ...


class _KlipperSide:
    """Homing, waiting, signs of life and stopping are the same for both boards."""

    HOME = ""
    REST = ""

    def __init__(self, link: Link, clock: Callable[[], float] = time.monotonic) -> None:
        self._link, self._clock = link, clock
        self._jobs: list[Reply] = []
        self._homing = False
        self._restart_asked = 0.0
        self._last_beat = self._last_check = -1.0
        self._check: Reply | None = None
        self._subscribe()

    def _subscribe(self) -> None:
        self._link.ask(
            "objects/subscribe",
            objects={"webhooks": None, "gcode_button power": None, "toolhead": ["position"]},
        )

    def now(self) -> float:
        return self._clock()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def _state(self) -> str:
        return self._link.status.get("webhooks", {}).get("state", "unknown")

    def power(self) -> bool:
        if self._homing:
            return True  # The board may be restarting. Homing itself fails without power.
        return self._link.status.get("gcode_button power", {}).get("state") == "PRESSED"

    def alive(self) -> None:
        now = self.now()
        if self._link.closed:
            raise Fault("The link to the motor software broke.")
        if self._homing:
            return
        if self._state() in ("shutdown", "error"):
            why = self._link.status["webhooks"].get("state_message", "").split("\n")[0]
            raise Fault(f"The motor board stopped: {why}")
        if now - self._last_beat > 0.5:
            self._last_beat = now
            self._link.run("HEARTBEAT")
        if self._check is None or self._check.done.is_set():
            if now - self._last_check > 0.5:
                self._last_check = now
                self._check = self._link.ask("info")
        elif now - self._last_check > 2.0:
            raise Fault("The motor software doesn't answer.")

    def _job(self, script: str, limit: int = SLOW_JOB) -> None:
        # Klipper can't run a heartbeat while it waits for a move, so a job gets its own time.
        self._jobs.append(
            self._link.run(
                f"UPDATE_DELAYED_GCODE ID=deadman DURATION={limit}\n{script}\nM400\nHEARTBEAT"
            )
        )

    def busy(self) -> bool:
        if self._homing and not self._jobs:
            return self._home_when_ready()
        for job in self._jobs:
            if not job.done.is_set():
                return True
            if job.error:
                error = job.error
                self._jobs = []
                if self._failed(error):
                    return False
                raise Fault(f"The motor board refused a move: {error}")
        self._jobs, self._homing = [], False
        return False

    def _failed(self, error: str) -> bool:
        """True if this error is an answer and not a problem."""
        return False

    def start_home(self) -> None:
        self._jobs, self._homing, self._restart_asked = [], True, 0.0

    def _home_when_ready(self) -> bool:
        """After a stop, Klipper needs a restart before it moves anything."""
        state = self._state()
        if state == "ready":
            self._job(self.HOME, limit=60)
        elif state in ("shutdown", "error") and not self._restart_asked:
            self._restart_asked = self.now()
            # Forget the old state, so that an old "ready" can't be mistaken for the new one.
            self._link.status.clear()
            self._link.ask("gcode/firmware_restart")
        elif self._restart_asked and self.now() - self._last_check > 1.0:
            self._last_check = self.now()
            self._subscribe()
        return True

    def halt(self, reason: str) -> None:
        self._jobs, self._homing = [], False
        self._link.ask("emergency_stop")

    def rest(self) -> None:
        self._link.run(f"UPDATE_DELAYED_GCODE ID=deadman DURATION=0\n{self.REST}\nM84")


class KlipperArm(_KlipperSide):
    HOME = "SET_PIN PIN=valve VALUE=0\nG28 Z\nG28 X\nG28 Y\nG90\nG1 Z68 F3000\nG1 X0 F6000\nSET_PIN PIN=pump VALUE=1"
    REST = "SET_PIN PIN=valve VALUE=0\nSET_PIN PIN=pump VALUE=0"

    def __init__(self, link: Link, sensors: ArmSensors, settings: ArmSettings | None = None) -> None:
        super().__init__(link)
        self._sensors, self._s = sensors, settings or ArmSettings()
        self._lift = 0.0
        self._feeling = False
        self._missed = False
        #: Share of full speed. Start at half.
        self.speed = 0.5

    def start_home(self) -> None:
        super().start_home()
        self._lift = 68.0

    def start_move(
        self, *, swing: float | None = None, lift: float | None = None, feed: float | None = None
    ) -> None:
        if swing is not None and min(self._lift, self._lift if lift is None else lift) < (
            self._s.travel_height
        ):
            raise Fault("The arm was told to turn while it was down.")
        words = [
            f"{axis}{value:.3f}"
            for axis, value in (("X", swing), ("Z", lift), ("Y", feed))
            if value is not None
        ]
        # The feed lift is slow: the config limits it to 8 mm/s when it moves alone.
        full = 8 * 60 if swing is None and lift is None else (300 if swing is not None else 120) * 60
        self._job(f"G90\nG1 {' '.join(words)} F{full * self.speed:.0f}")
        self._lift = self._lift if lift is None else lift

    def start_feel(self) -> None:
        self._feeling, self._missed = True, False
        self._job("PROBE PROBE_SPEED=15")

    def _failed(self, error: str) -> bool:
        if self._feeling and "No trigger on" in error:
            self._missed, self._feeling = True, False
            return True
        return False

    def felt(self) -> float | None:
        self._feeling = False
        if self._missed:
            return None
        reply = self._link.ask("objects/query", objects={"toolhead": ["position"]})
        if not reply.done.wait(1.0) or reply.error:
            raise Fault("The motor software doesn't say where the arm is.")
        self._lift = float(reply.result["status"]["toolhead"]["position"][2])
        return self._lift

    def suction(self, on: bool) -> None:
        self._link.run(f"SET_PIN PIN=valve VALUE={int(on)}")

    def pressure(self) -> float | None:
        return self._sensors.pressure()

    def weight(self) -> float | None:
        return self._sensors.weight()

    def photo(self) -> bytes:
        return self._sensors.photo()


class KlipperBelt(_KlipperSide):
    HOME = (
        "MANUAL_STEPPER STEPPER=belt ENABLE=1 SET_POSITION=0\n"
        "MANUAL_STEPPER STEPPER=rolls ENABLE=1 SET_POSITION=0\n"
        "HOME_LIFT"
    )
    REST = "MANUAL_STEPPER STEPPER=lift MOVE=0 SPEED=8"

    def __init__(
        self,
        link: Link,
        sensors: BeltSensors,
        pushers: Pushers,
        settings: BeltSettings | None = None,
    ) -> None:
        super().__init__(link)
        self._sensors, self._pushers, self._s = sensors, pushers, settings or BeltSettings()
        self._belt = self._rolls = 0.0
        self.speed = 0.5

    def start_home(self) -> None:
        super().start_home()
        self._belt = self._rolls = 0.0

    def start_belt(self, distance: float) -> None:
        self._belt += distance
        self._job(f"MANUAL_STEPPER STEPPER=belt MOVE={self._belt:.3f} SPEED={self._s.belt_speed * self.speed:.0f}")

    def start_rolls(self, distance: float) -> None:
        self._rolls += distance
        self._job(f"MANUAL_STEPPER STEPPER=rolls MOVE={self._rolls:.3f} SPEED={260 * self.speed:.0f}")

    def start_lift(self, height: float) -> None:
        if not 0 <= height <= self._s.lift_top:
            raise Fault("The feed lift was sent past its end.")
        self._job(f"MANUAL_STEPPER STEPPER=lift MOVE={height:.3f} SPEED=8")

    def start_pusher(self, bay: int, side: int) -> None:
        self._pushers.go(bay, side)

    def nip(self) -> float | None:
        return self._sensors.nip()

    def pile(self) -> float | None:
        return self._sensors.pile()

    def photo(self) -> bytes:
        return self._sensors.photo()

    def halt(self, reason: str) -> None:
        super().halt(reason)
        self._pushers.off()

    def rest(self) -> None:
        super().rest()
        self._pushers.off()
