"""Lines a photo up with a card's official picture, point by point.

The embedding says two pictures look alike; this says they are the same picture. The
right card shares hundreds of points that all agree on one position, where an unrelated
one shares a few dozen at most. It needs no clean card outline, so it also works for a
card in a hand, in a sleeve or upside down, and it gives back where the card is.
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from cardplatform.config import Settings, settings as default_settings
from cardplatform.recognition.images import ReferenceImageCache

logger = logging.getLogger(__name__)

# Reference pictures are 240x330; enlarging them finds far more usable points.
_REFERENCE_SIZE = (480, 660)
_PHOTO_LONG_SIDE = 1000
_POINTS = 2500
_RATIO = 0.75
_TOLERANCE_PX = 5.0
_KEEP_REFERENCES = 512
# Cards compared at once. Same points as one by one, in half the time (2026-12-26: 394 ms
# to 195 ms for 8 cards not seen before, 229 to 81 ms for 8 seen before).
_AT_ONCE = 8


@dataclass(frozen=True)
class Match:
    card_id: str
    # Points that agree on one position for the card.
    points: int
    # The card's corners in the photo, from its own top-left, clockwise.
    corners: np.ndarray | None = None


class CardVerifier:
    def __init__(self, settings: Settings | None = None) -> None:
        self._images = ReferenceImageCache(settings or default_settings)
        self._mine = threading.local()
        self._references: OrderedDict[str, tuple] = OrderedDict()
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(_AT_ONCE, thread_name_prefix="compare")

    @property
    def _sift(self):
        """One finder per thread: OpenCV does not promise that one can be shared."""
        if not hasattr(self._mine, "sift"):
            self._mine.sift = cv2.SIFT_create(_POINTS, contrastThreshold=0.02)
        return self._mine.sift

    def _reference(self, card_id: str) -> tuple:
        with self._lock:
            if card_id in self._references:
                self._references.move_to_end(card_id)
                return self._references[card_id]
        found: tuple = (None, None)
        path = self._images.path_for(card_id)
        if path.exists():
            try:
                with Image.open(path) as picture:
                    grey = picture.convert("L").resize(_REFERENCE_SIZE, Image.Resampling.LANCZOS)
                points, descriptors = self._sift.detectAndCompute(np.asarray(grey), None)
                if descriptors is not None:
                    found = (np.float32([p.pt for p in points]), _unit(descriptors))
            except (OSError, cv2.error):
                logger.warning("could not read the picture of %s", card_id, exc_info=True)
        with self._lock:
            self._references[card_id] = found
            if len(self._references) > _KEEP_REFERENCES:
                self._references.popitem(last=False)
        return found

    def has_picture(self, card_id: str) -> bool:
        return self._reference(card_id)[1] is not None

    def compare(self, photo: Image.Image, card_ids: list[str]) -> list[Match]:
        """One Match per card, most points first. A card with no picture scores 0."""
        grey = np.asarray(photo.convert("L"))
        scale = _PHOTO_LONG_SIDE / max(grey.shape)
        grey = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        points, seen = self._sift.detectAndCompute(grey, None)
        where = np.float32([p.pt for p in points])
        seen = None if seen is None else _unit(seen)
        matches = self._pool.map(lambda card_id: self._match(card_id, where, seen, scale), card_ids)
        return sorted(matches, key=lambda m: -m.points)

    def _match(self, card_id: str, where, seen, scale: float) -> Match:
        own, wanted = self._reference(card_id)
        if wanted is None or seen is None or len(seen) < 2:
            return Match(card_id, 0)
        # Nearest and second nearest by plain matrix product: several times faster than
        # OpenCV's matcher. For unit vectors, distance squared is 2 - 2 x product.
        close = wanted @ seen.T
        rows = np.arange(len(close))
        nearest = close.argmax(axis=1)
        first = close[rows, nearest]
        close[rows, nearest] = -np.inf
        clear = (1 - first) < _RATIO**2 * (1 - close.max(axis=1))
        if clear.sum() < 6:
            return Match(card_id, 0)
        # The same photo must always give the same answer.
        cv2.setRNGSeed(0)
        placed, agreeing = cv2.findHomography(
            own[clear],
            where[nearest[clear]],
            cv2.RANSAC,
            _TOLERANCE_PX,
        )
        if placed is None:
            return Match(card_id, 0)
        width, height = _REFERENCE_SIZE
        outline = np.float32([[[0, 0]], [[width, 0]], [[width, height]], [[0, height]]])
        corners = cv2.perspectiveTransform(outline, placed).reshape(4, 2)
        if not _card_like(corners):
            return Match(card_id, 0)
        return Match(card_id, int(agreeing.sum()), corners / scale)


def flatten(photo: Image.Image, corners: np.ndarray, size: tuple[int, int]) -> Image.Image:
    """The card, straight and the right way up. Unlike `rectify_from_corners` this trusts
    the order of the corners, so a card that lies upside down is turned."""
    width, height = size
    target = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    placed = cv2.getPerspectiveTransform(np.float32(corners), target)
    return Image.fromarray(cv2.warpPerspective(np.asarray(photo.convert("RGB")), placed, size))


def _unit(descriptors: np.ndarray) -> np.ndarray:
    return descriptors / np.maximum(np.linalg.norm(descriptors, axis=1, keepdims=True), 1e-6)


def _card_like(corners: np.ndarray) -> bool:
    """A real card seen by a camera stays a convex, unmirrored, card-shaped outline."""
    if not np.isfinite(corners).all() or not cv2.isContourConvex(corners.astype("float32")):
        return False
    if cv2.contourArea(corners.astype("float32"), oriented=True) <= 0:
        return False
    sides = [float(np.linalg.norm(corners[(i + 1) % 4] - corners[i])) for i in range(4)]
    across, down = sides[0] + sides[2], sides[1] + sides[3]
    return across > 1 and 0.9 <= down / across <= 2.2
