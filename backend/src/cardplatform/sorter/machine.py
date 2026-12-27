"""What the sorting machine last said about itself, and its messages for the owner's phone.

Kept in memory: the machine reports every two seconds, so nothing is lost when the app restarts.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict

from cardplatform.sorter.api_models import MachineMessage, MachineStatus

#: Without a report for this long, the machine is off or out of reach.
QUIET_AFTER = 10.0
_REMEMBERED = 500


class MachineBoard:
    def __init__(self, clock=time.monotonic) -> None:
        self._lock = threading.Lock()
        self._clock = clock
        self._status: MachineStatus | None = None
        self._at = 0.0
        self._pause = False
        self._heard: OrderedDict[str, None] = OrderedDict()

    def report(
        self, status: MachineStatus, messages: list[MachineMessage]
    ) -> tuple[list[MachineMessage], bool]:
        """The messages that are new, and whether someone asked for a pause."""
        with self._lock:
            self._status, self._at = status, self._clock()
            # A message comes again when our answer got lost. It must not ring the phone twice.
            new = [m for m in messages if m.id not in self._heard]
            for m in new:
                self._heard[m.id] = None
            while len(self._heard) > _REMEMBERED:
                self._heard.popitem(last=False)
            pause, self._pause = self._pause, False
            return new, pause and status.state == "running"

    def ask_pause(self) -> bool:
        with self._lock:
            if self._status is None or self._status.state != "running" or self._quiet() is None:
                return False
            self._pause = True
            return True

    def look(self) -> MachineStatus | None:
        """None when the machine has not been heard from lately."""
        with self._lock:
            return self._quiet()

    def _quiet(self) -> MachineStatus | None:
        return self._status if self._status and self._clock() - self._at < QUIET_AFTER else None
