"""The card app, for everything but the photos: setups, runs, and telling it how the machine is doing."""

from __future__ import annotations

import json
import urllib.request
from typing import Protocol


class App(Protocol):
    #: Each with `id`, `name` and `piles`, the names in order.
    def setups(self) -> list[dict]: ...

    #: The new run's number.
    def start(self, setup_id: int) -> int: ...

    def finish(self, run_id: int) -> None: ...

    #: Takes the machine's state, its messages for the owner, and cards that it sent to check me on its own.
    #: Answers `heard`, the messages and photo ids it has taken over, and `pause` when somebody pressed Pause in the app. All raise OSError without a link.
    def report(self, status: dict, messages: list[dict], moved: list[dict]) -> dict: ...


class CardApp:
    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._url, self._timeout = base_url.rstrip("/"), timeout

    def _call(self, method: str, path: str, body: object = None) -> object:
        request = urllib.request.Request(
            self._url + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as reply:
            return json.loads(reply.read() or b"null")

    def setups(self) -> list[dict]:
        return [
            {"id": s["id"], "name": s["name"], "piles": [b["name"] for b in s["bins"]]}
            for s in self._call("GET", "/sorter/setups")
        ]

    def start(self, setup_id: int) -> int:
        return self._call("POST", "/sorter/runs", {"setup_id": setup_id})["id"]

    def finish(self, run_id: int) -> None:
        self._call("POST", f"/sorter/runs/{run_id}/finish", {})

    def report(self, status: dict, messages: list[dict], moved: list[dict]) -> dict:
        return self._call("POST", "/sorter/machine", {"status": status, "messages": messages, "moved": moved})
