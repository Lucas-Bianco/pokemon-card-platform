"""The brain with an eye in front: it looks at the photo here first, in a thread of its own.

Alone it sorts by which way a card lies, which needs no card app. With the app it cuts the card out, so that
the app gets a small picture of the card and nothing else, and keeps cards that lie face down from it.
"""

from __future__ import annotations

import threading
import uuid
from typing import TYPE_CHECKING

from cardsorter.brain import Answer, Brain, Question
from cardsorter.settings import CHECK_ME

if TYPE_CHECKING:
    from cardsorter.eye import Eye

#: The piles of a sort by which way a card lies, in the order of their numbers.
WAYS = ("Right way up", "Upside down", "Face down")


class _Look:
    def __init__(self, brain: EyeBrain, photo: bytes, camera: int, tray: int) -> None:
        self._own_id = uuid.uuid4().hex
        self._answer: Answer | None = None
        self._asked: Question | None = None
        threading.Thread(target=self._look, args=(brain, photo, camera, tray), daemon=True).start()

    @property
    def photo_id(self) -> str:
        return self._asked.photo_id if self._asked else self._own_id

    def _look(self, brain: EyeBrain, photo: bytes, camera: int, tray: int) -> None:
        try:
            said = brain.see(photo, camera, tray)
        except Exception as error:  # noqa: BLE001 - whatever it was, the card must not be sorted on a guess
            said = Answer(CHECK_ME, f"The photo could not be looked at: {error!r}"[:200])
        if isinstance(said, Answer):
            self._answer = said
        else:
            self._asked = said

    def answer(self) -> Answer | None:
        return self._asked.answer() if self._asked else self._answer

    def lost(self) -> bool:
        return self._asked is not None and self._asked.lost()

    def again(self) -> None:
        if self._asked:
            self._asked.again()


class EyeBrain:
    def __init__(self, eyes: list[Eye], app: Brain | None = None) -> None:
        """One eye for each camera. Without `app` it sorts by which way a card lies."""
        if app is None and not all(eye.backs for eye in eyes):
            raise ValueError("show every camera the back of a card first, or it can't tell what lies face down")
        self._eyes, self._app = eyes, app

    def ask(self, photo: bytes, camera: int = 0, tray: int = 0) -> Question:
        return _Look(self, photo, camera, tray)

    def see(self, photo: bytes, camera: int, tray: int) -> Answer | Question:
        from cardsorter.eye import Facing, as_jpeg, as_picture

        seen = self._eyes[camera].look(tray, as_picture(photo))
        if seen.facing is Facing.EMPTY:
            return Answer(CHECK_ME, "No card in the photo.", empty=True)
        if self._app is None:
            if seen.facing is Facing.UNSURE:
                return Answer(CHECK_ME, "It can't tell which way up this lies.")
            return Answer([Facing.UP, Facing.DOWN, Facing.BACK].index(seen.facing) + 1)
        if seen.facing is Facing.BACK:
            return Answer(CHECK_ME, "It lies face down.")
        return self._app.ask(as_jpeg(seen.card), camera, tray)
