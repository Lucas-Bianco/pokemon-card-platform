"""Asks the card app which bin a card goes in.

No answer in time means "check me". A card is never sorted on a guess.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Protocol

from cardsorter.settings import CHECK_ME


@dataclass(frozen=True)
class Answer:
    bin: int
    reason: str | None = None
    name: str | None = None
    #: The app saw no card in the photo.
    empty: bool = False


class Question(Protocol):
    photo_id: str

    def answer(self) -> Answer | None: ...

    #: The app could not be reached. Asking again with the same photo is safe.
    def lost(self) -> bool: ...

    def again(self) -> None: ...


class Brain(Protocol):
    def ask(self, photo: bytes) -> Question: ...


def read_answer(status: int, body: bytes, bins: int) -> Answer:
    """What the app said. Anything unexpected becomes "check me"."""
    if status == 204:
        return Answer(CHECK_ME, "No card in the photo.", empty=True)
    try:
        said = json.loads(body.decode("utf-8"))
        number = said["bin"]
        card = said.get("card") or {}
        if type(number) is not int or not 0 <= number <= bins:
            return Answer(CHECK_ME, f"The app named a bin this side doesn't have: {number}.")
        return Answer(number, said.get("reason"), card.get("name"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return Answer(CHECK_ME, "The app's answer could not be read.")


class _AppQuestion:
    def __init__(self, brain: AppBrain, photo: bytes) -> None:
        self.photo_id = uuid.uuid4().hex
        self._brain, self._photo = brain, photo
        self._answer: Answer | None = None
        self._lost = False
        self.again()

    def answer(self) -> Answer | None:
        return self._answer

    def lost(self) -> bool:
        return self._lost

    def again(self) -> None:
        self._lost = False
        threading.Thread(target=self._send, daemon=True).start()

    def _send(self) -> None:
        try:
            self._answer = self._brain.send(self.photo_id, self._photo)
        except (OSError, urllib.error.URLError):
            self._lost = True


class AppBrain:
    def __init__(self, base_url: str, run_id: int, bins: int, timeout: float = 5.0) -> None:
        self._url = f"{base_url.rstrip('/')}/sorter/runs/{run_id}/cards"
        self._bins, self._timeout = bins, timeout

    def ask(self, photo: bytes) -> Question:
        return _AppQuestion(self, photo)

    def send(self, photo_id: str, photo: bytes) -> Answer:
        edge = uuid.uuid4().hex
        body = (
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="card.jpg"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
        ).encode() + photo + f"\r\n--{edge}--\r\n".encode()
        request = urllib.request.Request(
            f"{self._url}?photo_id={photo_id}&skip_empty=true",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={edge}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as reply:
                return read_answer(reply.status, reply.read(), self._bins)
        except urllib.error.HTTPError as error:
            if error.code >= 500:
                raise
            return Answer(CHECK_ME, f"The app refused the photo ({error.code}).")
