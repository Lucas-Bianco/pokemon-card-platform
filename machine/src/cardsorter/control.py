"""Running, paused or stopped, and who may change that.

- Paused: everything stands still, and the program still knows where each card is.
- Stopped: power or trust was lost. The machine has to find its ends again.

Either way only a person pressing Resume starts it again. The program itself never does.
"""

from __future__ import annotations

import threading
from enum import Enum


class State(str, Enum):
    STOPPED = "stopped"
    PAUSED = "paused"
    RUNNING = "running"
    FINISHED = "finished"


class Stopped(Exception):
    """Unwinds whatever the machine was doing. The motors are already off."""


class Control:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.state = State.STOPPED
        self.reason = "Ready. Press Resume to start."
        self._pause: str | None = None

    def resume(self) -> bool:
        with self._lock:
            if self.state is State.RUNNING:
                return False
            self.state, self.reason, self._pause = State.RUNNING, "", None
            return True

    def ask_pause(self, reason: str = "Paused.") -> None:
        """Takes effect at the next safe moment."""
        with self._lock:
            if self.state is State.RUNNING and self._pause is None:
                self._pause = reason

    @property
    def pause_wanted(self) -> bool:
        return self._pause is not None

    def pause_now(self, reason: str | None = None) -> None:
        with self._lock:
            if self.state is State.RUNNING:
                self.state = State.PAUSED
                self.reason = reason or self._pause or "Paused."
            self._pause = None

    def stop(self, reason: str) -> None:
        with self._lock:
            # The first reason is the cause. What follows is only its result.
            if self.state is not State.STOPPED:
                self.state, self.reason, self._pause = State.STOPPED, reason, None

    def finish(self, reason: str) -> None:
        with self._lock:
            if self.state is State.RUNNING:
                self.state, self.reason, self._pause = State.FINISHED, reason, None
