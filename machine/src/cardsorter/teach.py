"""Shows the cameras what an empty tray and the back of a card look like, and keeps that on disk.

Both lessons are runs of the ring with the same checks as a sort. They first empty every tray into Check me.
"""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

import numpy as np

from cardsorter.brain import Answer
from cardsorter.control import Control, Stopped
from cardsorter.eye import Eye, as_picture, like, odd, plain
from cardsorter.hardware import Pick, RingHardware
from cardsorter.ring import RingSorter, _Card
from cardsorter.settings import CHECK_ME, RingSettings

TRAYS, BACK = "trays", "back"
#: Average brightness of a tray photo, from 0 to 255. Outside this the lamp or the camera is wrong.
_LIGHT = (20, 235)
#: How much alike one card has to look to two cameras.
_SAME = 0.75
#: Two backs count as one kind from this share of how much a back looks like itself, which is under 1 too.
_SAME_BACK = 0.95


class Odd(Exception):
    """What a camera saw can't be right. The message says what to do about it."""


class Taught:
    """What the cameras were shown. Cameras go by their place on the ring, so that adding a feeder later
    doesn't mix them up, and only the new camera has to be shown the trays."""

    def __init__(self, folder: Path | str, settings: RingSettings, per_mm: float) -> None:
        self._folder, self._per_mm = Path(folder), per_mm
        self._places, self._trays = settings.camera_places, settings.places
        self.eyes = [Eye(per_mm) for _ in self._places]
        #: Cameras whose scale a raw card has measured, by place. `per_mm` is only the planned one.
        self._measured: set[int] = set()
        #: Each back as every camera saw it, by a name of its own.
        self.backs: dict[str, list[np.ndarray]] = {}
        self.trays_at: float | None = None
        #: Trays of cameras that aren't fitted now.
        self._others: dict[str, np.ndarray] = {}
        self._load()

    def _load(self) -> None:
        for key, picture in self._read("trays").items():
            what, _, tray = key.partition("_")
            place = int(tray) if what == "scale" else int(what)
            if place not in self._places:
                self._others[key] = picture
            elif what == "scale":
                self.eyes[self._places.index(place)].per_mm = float(picture)
                self._measured.add(place)
            else:
                self.eyes[self._places.index(place)].empty[int(tray)] = picture
        if self.trays_done:
            self.trays_at = (self._folder / "trays.npz").stat().st_mtime
        for key, picture in self._read("backs").items():
            self.backs.setdefault(key.split("_")[0], []).append(picture)
        self._share_backs()

    def _read(self, name: str) -> dict[str, np.ndarray]:
        """Nothing if the file is gone, damaged, or from a camera at another height: then it asks again."""
        try:
            with np.load(self._folder / f"{name}.npz") as file:
                found = {key: file[key] for key in file.files}
            if float(found.pop("per_mm")) != self._per_mm:
                return {}
            return found
        except Exception:  # noqa: BLE001 - a damaged zip raises many kinds
            return {}

    def _write(self, name: str, what: dict[str, np.ndarray]) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        new = self._folder / f"{name}.new"
        with open(new, "wb") as file:
            np.savez(file, per_mm=self._per_mm, **what)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, self._folder / f"{name}.npz")

    def _share_backs(self) -> None:
        """A back looks the same to every camera, so each one knows them all."""
        for eye in self.eyes:
            eye.backs = [card for cards in self.backs.values() for card in cards]

    @property
    def trays_done(self) -> bool:
        return all(set(eye.empty) >= set(range(self._trays)) for eye in self.eyes)

    @property
    def measured(self) -> bool:
        return self._measured >= set(self._places)

    def learn_trays(self, seen: list[dict[int, np.ndarray]]) -> None:
        """One dict for each camera: tray number to what `Eye.rough` made of it. All of them or none."""
        for camera, trays in enumerate(seen, 1):
            light = float(np.mean([picture.mean() for picture in trays.values()]))
            if light < _LIGHT[0]:
                raise Odd(f"Camera {camera} sees almost nothing. Check its light and lens cap, then press Resume.")
            if light > _LIGHT[1]:
                raise Odd(f"Camera {camera} gets too much light. Dim its light, then press Resume.")
            if wrong := odd(trays):
                raise Odd(
                    f"Camera {camera} sees something in tray {wrong[0] + 1}. Take it out, then press Resume."
                )
        for eye, trays in zip(self.eyes, seen, strict=True):
            eye.empty = dict(trays)
        # New tray pictures are often taken because a camera was moved, so its scale has to be measured again.
        self._measured = set()
        self._write_trays(self.eyes, self._measured)
        self.trays_at = time.time()

    def _write_trays(self, eyes: list[Eye], measured: set[int]) -> None:
        """The scales go in the same file, because the tray pictures only hold for their own scale."""
        fitted = {f"{p}_{t}": x for p, e in zip(self._places, eyes, strict=True) for t, x in e.empty.items()}
        scales = {f"scale_{p}": np.float64(e.per_mm) for p, e in zip(self._places, eyes, strict=True) if p in measured}
        self._write("trays", self._others | fitted | scales)

    def set_scales(self, eyes: list[Eye]) -> None:
        """Takes over eyes that a raw card has measured."""
        self._write_trays(eyes, set(self._places))
        # The trays themselves were photographed earlier.
        if self.trays_at:
            os.utime(self._folder / "trays.npz", (self.trays_at, self.trays_at))
        self.eyes, self._measured = eyes, set(self._places)
        self._share_backs()

    def check_back(self, cards: list[np.ndarray | None]) -> None:
        for camera, card in enumerate(cards, 1):
            if card is None:
                raise Odd(
                    f"Camera {camera} didn't see the card. Check that the camera hasn't moved. "
                    "If it has, photograph the empty trays again."
                )
            if plain(card):
                raise Odd(
                    "This back is too plain to know it by. Cards with it will go to Check me when they lie face down."
                )
            if like(card, cards[0]) < _SAME:
                raise Odd(
                    f"Cameras 1 and {camera} don't see the same picture. Check their lights and lenses, "
                    "then press Resume."
                )

    def add_back(self, cards: list[np.ndarray]) -> None:
        """Takes the place of the same back from before."""
        same = _SAME_BACK * like(cards[0], cards[0])
        others = {n: old for n, old in self.backs.items() if like(cards[0], old[0]) < same}
        self._set_backs(others | {uuid.uuid4().hex: cards})

    def forget_back(self, name: str) -> None:
        self._set_backs({n: cards for n, cards in self.backs.items() if n != name})

    def _set_backs(self, backs: dict[str, list[np.ndarray]]) -> None:
        self._write("backs", {f"{n}_{i}": card for n, cards in backs.items() for i, card in enumerate(cards)})
        self.backs = backs
        self._share_backs()


class Lesson(RingSorter):
    """One round of the ring with every tray empty, or with one card that lies face down."""

    def __init__(
        self, hw: RingHardware, control: Control, taught: Taught, what: str, settings: RingSettings
    ) -> None:
        super().__init__(hw, None, control, [], settings)
        self.what, self._taught = what, taught
        self.doing = ""
        #: The back as each camera saw it, for a person to look at.
        self.found: list[np.ndarray] = []
        #: The cameras with the scale that a raw card showed. They count once a person keeps the pictures.
        self.eyes: list[Eye] = []

    def keep(self) -> None:
        if self.eyes:
            self._taught.set_scales(self.eyes)
        if self.found:
            self._taught.add_back(self.found)

    def _work(self) -> None:
        self.found, self.eyes = [], []
        self.doing = "Emptying the trays into Check me"
        self._begin()
        try:
            said = self._look_at_trays() if self.what == TRAYS else self._look_at_back()
        except Odd as wrong:
            self._give_up(str(wrong))
        except OSError:
            self._give_up("The pictures couldn't be saved. Is the memory card full?")
        self._hw.rest()
        self.control.finish(said)

    def _give_up(self, reason: str) -> None:
        """Something for a person to put right. Nothing is wrong with the machine itself."""
        self._hw.rest()
        self.control.stop(reason)
        raise Stopped(reason)

    def _pick(self) -> None:
        """A sort lets its feeders go on by themselves. Here one card is enough."""

    def _picture(self, camera: int) -> np.ndarray:
        try:
            return as_picture(self._hw.photo_at(camera))
        except ValueError:
            raise Odd(f"Camera {camera + 1} gives no picture. Check its cable, then press Resume.") from None

    def _number(self, place: int) -> int:
        return (place - self._moved) % self._s.places

    def _look_at_trays(self) -> str:
        seen: list[dict[int, np.ndarray]] = [{} for _ in self._s.camera_places]
        for i in range(self._s.places):
            self.doing = f"Photographing the trays, stop {i + 1} of {self._s.places}"
            self._wait(self._s.settle_time)
            for feeder in range(len(self.feeders)):
                if self._hw.tray_empty(feeder) is False:
                    raise Odd(
                        f"A tray still holds a card. It is one place before feeder {feeder + 1}. "
                        "Press the red button, take the card out, press START, then press Resume."
                    )
            for camera, place in enumerate(self._s.camera_places):
                seen[camera][self._number(place)] = self._taught.eyes[camera].rough(self._picture(camera))
                self._tick()
            self._step(look=False)
        self._taught.learn_trays(seen)
        return "The cameras know the empty trays."

    def _look_at_back(self) -> str:
        self.doing = "Picking up the card"
        two = self._lift_one() is Pick.TWO
        feeder = self.feeders[0]
        for _ in range(self._s.places):
            tray = self._at(feeder.place)
            if not (tray.card or tray.open or tray.unseen):
                break
            self._step()
        else:
            raise Odd("No tray is empty. Press the red button, clear the trays, press START, then press Resume.")
        self._hw.start_load(0)
        feeder.hand = Pick.ONE
        tray.card = _Card(answer=Answer(CHECK_ME))
        self._wait(self._s.load_time)
        self._see_cards_leave([feeder])
        self._finish_moves()
        self.doing = "Carrying the card past the cameras"
        number, photos = self._number(feeder.place), {}
        while len(photos) < len(self._s.camera_places) or self._at(self._s.check_place) is not tray:
            self._step()
            self._wait(self._s.settle_time)
            for camera, place in enumerate(self._s.camera_places):
                if self._at(place) is tray and camera not in photos:
                    photos[camera] = self._picture(camera)
        self._need_check_me()
        self._hw.start_drop(self._s.check_place)
        self._wait(self._s.drop_time)
        self._finish_moves()
        self._opened(self._s.check_place)
        tray.card = None
        if two:
            raise Odd("Two cards came out together. They are in Check me. Put one in feeder 1, then press Resume.")
        # Sleeves and toploaders differ too much in size to measure with.
        measured = self._measure(number, photos) if self._s.kind == "raw" else []
        eyes = measured or self._taught.eyes
        cards = [eyes[camera].card_in(number, photos[camera]) for camera in sorted(photos)]
        self._taught.check_back(cards)
        self.found, self.eyes = cards, measured
        return "Is this the back of the card, whole and sharp? The card is in Check me."

    def _measure(self, tray: int, photos: dict[int, np.ndarray]) -> list[Eye]:
        eyes = []
        for camera, eye in enumerate(self._taught.eyes):
            if eye.card_in(tray, photos[camera]) is None:
                continue
            if (per_mm := eye.measure(tray, photos[camera])) is None:
                raise Odd(
                    f"Camera {camera + 1} can't measure the card. Use a raw card with straight edges. If that "
                    "doesn't help, check that the camera sits at the right height and points straight down."
                )
            eyes.append(eye.at(per_mm, photos[camera]))
        # A camera that sees no card is told about by the check that follows.
        return eyes if len(eyes) == len(photos) else []

    def _lift_one(self) -> Pick:
        for _ in range(self._s.misses_before_help):
            self._hw.start_pick(0)
            end = self._hw.now() + self._s.pick_time_limit
            while (said := self._hw.picked(0)) is Pick.BUSY:
                if self._hw.now() > end:
                    self._stop("Feeder 1 got stuck while lifting a card.")
                self._tick()
            if said is None:
                self._stop("The card sensor of feeder 1 doesn't answer.")
            if said is Pick.EMPTY:
                raise Odd("Feeder 1 is empty. Put a card in with its back up, then press Resume.")
            if said is not Pick.MISSED:
                return said
        raise Odd("Feeder 1 can't pick up the card. Straighten it, then press Resume.")
