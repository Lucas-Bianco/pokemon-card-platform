"""Drawn cards in drawn trays, so that the eye can be tried without a camera. None is a real card."""

from __future__ import annotations

import random

import cv2
import numpy as np

from cardsorter.eye import CARD, as_jpeg

#: What a tray photo shows, in mm.
SIGHT = (148, 83)


def card(seed: int = 0, border: tuple[int, int, int] = (235, 205, 60)) -> np.ndarray:
    """A card as they usually look: a name on top, a picture under it, then text."""
    rng = random.Random(seed)
    c = np.full((880, 630, 3), border, np.uint8)
    body = [rng.randint(120, 230) for _ in range(3)]
    cv2.rectangle(c, (30, 30), (600, 850), body, -1)
    cv2.putText(c, "Drawnling", (50, 85), cv2.FONT_HERSHEY_DUPLEX, 1.4, (20, 20, 20), 3)
    cv2.putText(c, "70", (510, 85), cv2.FONT_HERSHEY_DUPLEX, 1.3, (200, 30, 30), 3)
    cv2.rectangle(c, (55, 110), (575, 430), [rng.randint(40, 200) for _ in range(3)], -1)
    cv2.circle(c, (300 + rng.randint(-60, 60), 280), 110, [rng.randint(0, 255) for _ in range(3)], -1)
    for y in range(500, 760, 42):
        cv2.putText(c, "draw a card and then draw", (60, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (30, 30, 30), 2)
    cv2.putText(c, "12/80", (480, 830), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2)
    return c


def back() -> np.ndarray:
    c = np.full((880, 630, 3), (30, 50, 140), np.uint8)
    cv2.ellipse(c, (315, 440), (200, 280), 0, 0, 360, (200, 60, 40), -1)
    cv2.ellipse(c, (315, 440), (120, 170), 0, 0, 360, (230, 220, 200), -1)
    return c


def photo(
    what: np.ndarray | None = None, turn: float = 0.0, off: tuple[float, float] = (0, 0), tray: float = 90,
    light: float = 1.0, seed: int = 0, per_mm: float = 10.0, nearer: float = 1.0,
) -> np.ndarray:
    """What a camera gives: the tray lying sideways, and a card in it. `turn` of 180 lies the other way.
    A camera that hangs too low shows everything larger: `nearer` is how much."""
    wide, high = (int(side * per_mm) for side in SIGHT)
    per_mm *= nearer
    img = np.full((high, wide, 3), tray, np.float32)
    line = int(30 * per_mm)
    cv2.line(img, (0, line), (wide, line), (tray * 0.6,) * 3, int(per_mm))
    if what is not None:
        # Its top points to the left of the picture, which the eye turns to the bottom.
        m = cv2.getRotationMatrix2D((315, 440), 90 + 180 + turn, per_mm * CARD[0] / 630)
        m[:, 2] += (wide / 2 + off[0] * per_mm - 315, high / 2 + off[1] * per_mm - 440)
        over = cv2.warpAffine(np.ones((880, 630), np.float32), m, (wide, high))[..., None]
        img = img * (1 - over) + cv2.warpAffine(what, m, (wide, high)) * over
    img = img * light + np.random.default_rng(seed).normal(0, 3, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


class Pictured:
    """Goes in front of a pretend ring, and makes its cameras give pictures instead of card names."""

    per_mm = 10.0
    #: How bright the lamp of each camera is. 1 is normal.
    lamps: dict[int, float] = {}
    #: How much too large each camera shows things, because it hangs too low. 1 is as planned.
    nearer: dict[int, float] = {}
    #: What a card looks like, by its name, and how it is turned.
    faces: dict[str, tuple[np.ndarray, float]] = {}

    def photo_at(self, camera: int) -> bytes:
        name = super().photo_at(camera).decode()
        what, turn = self.faces[name] if name else (None, 0.0)
        number = self._tray(self.s.camera_places[camera])
        # No two trays look quite the same.
        return as_jpeg(photo(
            what, turn, tray=86 + number % 5, light=self.lamps.get(camera, 1.0), seed=number, per_mm=self.per_mm,
            nearer=self.nearer.get(camera, 1.0),
        ))
