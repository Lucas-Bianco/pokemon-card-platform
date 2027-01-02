"""Asks the card app which bin a card goes in.

No answer in time means "check me". A card is never sorted on a guess.
"""

from __future__ import annotations

import json
import threading
import time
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
    #: The machine's own reason for check me. The app has to be told, as it may think otherwise.
    why: str | None = None


class Question(Protocol):
    photo_id: str

    def answer(self) -> Answer | None: ...

    #: The app could not be reached. Asking again with the same photo is safe.
    def lost(self) -> bool: ...

    def again(self) -> None: ...


class Brain(Protocol):
    #: `camera` and `tray` say whose photo it is, for a brain that knows what each empty tray looks like.
    def ask(self, photo: bytes, camera: int = 0, tray: int = 0) -> Question: ...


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
        """A short gap in the link is tried again. A slow answer isn't: the app is still working on it,
        and the card goes to check me when its time is up."""
        for wait in (*self._brain.try_again, None):
            try:
                self._answer = self._brain.send(self.photo_id, self._photo)
                return
            except OSError as error:
                if isinstance(getattr(error, "reason", error), TimeoutError):
                    return
            if wait is not None:
                time.sleep(wait)
        self._lost = True


class AppBrain:
    #: Seconds before each new try when the app can't be reached.
    try_again: tuple[float, ...] = (0.3, 1.0)

    def __init__(
        self, base_url: str, run_id: int, bins: int, timeout: float = 10.0, cut_out: bool = False
    ) -> None:
        """With `cut_out` the photos show one card and nothing else, so the app needn't look for it."""
        self._url = f"{base_url.rstrip('/')}/sorter/runs/{run_id}/cards"
        self._bins, self._timeout = bins, timeout
        self._more = "&cut_out=true" if cut_out else ""

    def ask(self, photo: bytes, camera: int = 0, tray: int = 0) -> Question:
        return _AppQuestion(self, photo)

    def send(self, photo_id: str, photo: bytes) -> Answer:
        edge = uuid.uuid4().hex
        body = (
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="card.jpg"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
        ).encode() + photo + f"\r\n--{edge}--\r\n".encode()
        request = urllib.request.Request(
            f"{self._url}?photo_id={photo_id}&skip_empty=true{self._more}",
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
