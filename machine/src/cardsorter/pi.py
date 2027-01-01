"""Small boards on the Pi's own pins. Needs nothing installed except gpiozero, which Raspberry Pi OS has.

NOT TRIED ON REAL BOARDS YET.
"""

from __future__ import annotations

import time
from typing import Protocol


class Bus(Protocol):
    def write(self, address: int, data: bytes) -> None: ...

    def read(self, address: int, count: int) -> bytes: ...


class I2C:
    """The Pi's I2C pins (GPIO2 and GPIO3). Switch I2C on with raspi-config first."""

    SLAVE = 0x0703

    def __init__(self, path: str = "/dev/i2c-1") -> None:
        self._file = open(path, "r+b", buffering=0)

    def _to(self, address: int) -> None:
        import fcntl

        fcntl.ioctl(self._file, self.SLAVE, address)

    def write(self, address: int, data: bytes) -> None:
        self._to(address)
        self._file.write(data)

    def read(self, address: int, count: int) -> bytes:
        self._to(address)
        return self._file.read(count)


class Servos:
    """PCA9685 servo board."""

    #: Pulses outside this can push a small servo against its own end stop, where it gets hot.
    SHORTEST, LONGEST = 600, 2400

    def __init__(self, bus: Bus, address: int = 0x40) -> None:
        self._bus, self._at = bus, address
        bus.write(address, bytes([0x00, 0x30]))  # Asleep, or it ignores a new frequency.
        bus.write(address, bytes([0xFE, 121]))  # 50 pulses a second.
        bus.write(address, bytes([0x00, 0x20]))  # Awake, registers count up by themselves.
        time.sleep(0.001)
        self.all_off()

    def go(self, channel: int, pulse: int) -> None:
        """`pulse` in microseconds, about 1500 in the middle."""
        if not self.SHORTEST <= pulse <= self.LONGEST:
            raise ValueError(f"A servo pulse has to be {self.SHORTEST} to {self.LONGEST}.")
        ticks = round(pulse * 50 * 4096 / 1_000_000)
        self._bus.write(self._at, bytes([0x06 + 4 * channel, 0, 0, ticks & 0xFF, ticks >> 8]))

    def off(self, channel: int) -> None:
        """No signal: the servo goes limp and stays cool."""
        self._bus.write(self._at, bytes([0x06 + 4 * channel, 0, 0, 0, 0x10]))

    def all_off(self) -> None:
        self._bus.write(self._at, bytes([0xFA, 0, 0, 0, 0x10]))


class Volts:
    """ADS1115 input board, plug A0. Its sensor must run from 3.3 V, like the board."""

    def __init__(self, bus: Bus, address: int = 0x48) -> None:
        self._bus, self._at = bus, address

    def read(self) -> float:
        self._bus.write(self._at, bytes([0x01, 0xC3, 0xE3]))  # One reading of A0, range 4.096 V, fastest.
        time.sleep(0.0015)
        self._bus.write(self._at, bytes([0x00]))
        return int.from_bytes(self._bus.read(self._at, 2), "big", signed=True) * 4.096 / 32768


def eye(pin: int):
    """A TCRT5000 board's digital output. True when something is in front of it. Run it from 3.3 V."""
    from gpiozero import DigitalInputDevice

    device = DigitalInputDevice(pin, pull_up=True)  # These boards pull the wire low when they see something.
    return lambda: bool(device.is_active)
