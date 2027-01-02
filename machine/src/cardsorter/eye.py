"""Looks at a card lying in its tray: cuts it out of the picture and sees which way it lies.

It runs on the machine's own computer in a few thousandths of a second and needs no link to the card app.
The card lies sideways in the picture, within a few millimeters of the middle, and its size is known. So it
looks for the one place where the four edges of a card fit, which also works for a card with a dark border on a
dark tray.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from importlib.resources import files

import cv2
import numpy as np

CARD = (63.0, 88.0)
#: How the cut-out is sent to the app, in pixels per mm.
SHARP = 10.0
#: Search picture, in pixels per mm.
_ROUGH = 3.0
#: The tray leaves a card this much room, in mm and degrees.
_OFF = (9.0, 9.0)
#: Width of the strip around a card that should look like tray, in search pixels.
_RIM = 6
_TURNS = np.arange(-7.5, 7.6, 1.5)
#: A camera may hang this much nearer or further than planned.
#: At the right size a card fits 0.75 or better, and at a wrong one 0.5 at most.
_SIZE_FITS = 0.6
_SIZES = [round(0.85 + 0.005 * i, 3) for i in range(61)]
#: What the facing check looks at.
SMALL = (30, 42)


#: Less of a card's place changed than this: there is no card.
_CARD_THERE = 0.35
#: How clear the facing check has to be. On 3,043 cards of 25 sets it never learned from, each tried five times
#: as a poor photo, this left 0.1% wrong and 1.2% unsure.
_CLEAR = 4.0
#: How much a card has to look like the taught back, from -1 to 1.
_BACK = 0.75


class Facing(Enum):
    UP = "right way up"
    DOWN = "upside down"
    BACK = "face down"
    UNSURE = "unsure"
    EMPTY = "no card"


@dataclass(frozen=True)
class Seen:
    facing: Facing
    #: The card alone, standing, in RGB. Turned the right way up when that is known. None without a card.
    card: np.ndarray | None = None


def _edges(grey: np.ndarray, axis: int) -> np.ndarray:
    step = np.zeros_like(grey)
    if axis == 1:
        step[:, 2:] = np.abs(grey[:, 2:] - grey[:, :-2])
    else:
        step[2:, :] = np.abs(grey[2:, :] - grey[:-2, :])
    # A shiny spot or a bold picture must not outweigh a long faint edge.
    return np.minimum(step, 24.0)


def rough(picture: np.ndarray, per_mm: float) -> np.ndarray:
    """The small picture the search works on. One of an empty tray helps to find a card in that tray."""
    scale = _ROUGH / per_mm
    small = cv2.resize(picture, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA).astype(np.float32)
    return cv2.GaussianBlur(small, (0, 0), 0.8)


def find(picture: np.ndarray, per_mm: float, empty: np.ndarray | None = None) -> tuple[float, float, float, float]:
    """Middle of the card in pixels, its turn in degrees, and how well its edges fit. `picture` is standing,
    and `empty` is what `rough` made of the same tray without a card."""
    scale = _ROUGH / per_mm
    small = rough(picture, per_mm)
    if empty is None:
        grey = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    else:
        return _find_changed(small, empty, scale)
    high, wide = grey.shape
    w, h = (int(round(side * _ROUGH)) for side in CARD)
    mid = (wide / 2, high / 2)
    dx, dy = (int(off * _ROUGH) for off in _OFF)
    best = (-1.0, 0.0, 0.0, 0.0)
    for turn in _TURNS:
        placed = cv2.getRotationMatrix2D(mid, float(turn), 1.0)
        flat = cv2.warpAffine(grey, placed, (wide, high), borderMode=cv2.BORDER_REPLICATE)
        # The corners are round, and the card is not quite in the middle: leave the ends out.
        top, left = int(mid[1] - h / 2) + dy, int(mid[0] - w / 2) + dx
        across = _edges(flat[top : int(mid[1] + h / 2) - dy], 1).mean(axis=0)
        down = _edges(flat[:, left : int(mid[0] + w / 2) - dx], 0).mean(axis=1)
        x, fit_x = _pair(across, w, mid[0], dx)
        y, fit_y = _pair(down, h, mid[1], dy)
        if fit_x + fit_y > best[0]:
            best = (fit_x + fit_y, x, y, float(turn))
    fit, x, y, turn = best
    back = cv2.invertAffineTransform(cv2.getRotationMatrix2D(mid, turn, 1.0))
    at = back @ np.array([x, y, 1.0])
    return float(at[0] / scale), float(at[1] / scale), turn, float(fit)


def _find_changed(small: np.ndarray, empty: np.ndarray, scale: float) -> tuple[float, float, float, float]:
    """Where a card-sized shape covers most of what changed since the tray was empty. The last number
    is the share of it that changed, less the share of a strip around it."""
    # Room for the search at the sides, where the picture ends. More if the scale is far off.
    need = [(side + 2 * off) * _ROUGH + 2 * _RIM + 4 for side, off in zip(CARD[::-1], _OFF, strict=True)]
    room = max(24, *(int(np.ceil((n - has) / 2)) for n, has in zip(need, small.shape, strict=False)))
    changed = _changed(small, empty, room)
    high, wide = changed.shape
    w, h = (int(round(side * _ROUGH)) for side in CARD)
    mid = (wide / 2, high / 2)
    dx, dy = (int(off * _ROUGH) for off in _OFF)
    best = (-1.0, 0.0, 0.0, 0.0)
    for turn in _TURNS:
        total = _turned(changed, float(turn))
        fits, left, top = _fits(total, mid, w, h, dx, dy)
        y, x = np.unravel_index(int(fits.argmax()), fits.shape)
        if fits[y, x] > best[0]:
            best = (float(fits[y, x]), left + x + w / 2, top + y + h / 2, float(turn))
    fit, x, y, turn = best
    at = cv2.invertAffineTransform(cv2.getRotationMatrix2D(mid, turn, 1.0)) @ np.array([x, y, 1.0]) - room
    return float(at[0] / scale), float(at[1] / scale), turn, fit


def measure(picture: np.ndarray, per_mm: float, empty: np.ndarray) -> float | None:
    """How many pixels a mm really is, going by a raw card in the picture, when it was thought to be `per_mm`.
    None if no card of any size near that fits."""
    changed = _changed(rough(picture, per_mm), empty, 48)
    high, wide = changed.shape
    mid = (wide / 2, high / 2)
    dx, dy = (int(off * _ROUGH) for off in _OFF)
    best = (-1.0, 0.0, 0.0, 0.0, 0.0)
    for turn in _TURNS:
        total = _turned(changed, float(turn))
        for size in _SIZES:
            w, h = (int(round(side * _ROUGH * size)) for side in CARD)
            fits, left, top = _fits(total, mid, w, h, dx, dy)
            y, x = np.unravel_index(int(fits.argmax()), fits.shape)
            if fits[y, x] > best[0]:
                best = (float(fits[y, x]), left + x + w / 2, top + y + h / 2, float(turn), size)
    fit, x, y, turn, size = best
    if fit < _SIZE_FITS:
        return None
    at = cv2.invertAffineTransform(cv2.getRotationMatrix2D(mid, turn, 1.0)) @ np.array([x, y, 1.0]) - 48
    return _by_edges(picture, per_mm, per_mm * size, (at[0] * per_mm / _ROUGH, at[1] * per_mm / _ROUGH), turn)


def _by_edges(
    picture: np.ndarray, guess: float, near: float, at: tuple[float, float], turn: float
) -> float | None:
    """The search above takes a blurred edge for card and comes out a little large. This looks for the edges
    themselves: where the picture changes most, close to where they should be."""
    grey = cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY).astype(np.float32)
    best: tuple[float, float] | None = None
    for more in np.arange(-1.5, 1.6, 0.25):
        # Straight, standing, in pixels of 0.1 mm if `near` were right.
        wide, high = (int((side + 12) * SHARP) for side in CARD)
        placed = cv2.getRotationMatrix2D(at, turn + float(more), SHARP / near)
        placed[:, 2] += np.array((wide, high)) / 2 - at
        flat = cv2.GaussianBlur(cv2.warpAffine(grey, placed, (wide, high), borderValue=-1.0), (0, 0), 3)
        sides, clear = [], []
        for strip, length in ((flat[high // 4 : -high // 4], CARD[0]), (flat[:, wide // 4 : -wide // 4].T, CARD[1])):
            step = np.abs(np.diff(strip, axis=1).mean(axis=0))
            ends = []
            for end in (-1, 1):
                mid = (len(step) + 1) / 2 + end * length * SHARP / 2
                first = int(mid - 2.5 * SHARP)
                part = step[max(first, 0) : int(mid + 2.5 * SHARP)]
                i = int(part.argmax())
                if 0 < i < len(part) - 1:
                    low, top, after = part[i - 1 : i + 2]
                    i += 0.5 * (low - after) / min(low - 2 * top + after, -1e-9)
                ends.append(max(first, 0) + i)
                clear.append(float(part.max()))
            sides.append((ends[1] - ends[0]) / (length * SHARP))
        # Straight edges are sharpest.
        if best is None or min(clear) > best[0]:
            best = (min(clear), sides[0], sides[1])
    clear, across, down = best
    found = near * (across + down) / 2
    if clear < 0.15 or abs(across / down - 1) > 0.02 or not _SIZES[0] < found / guess < _SIZES[-1]:
        return None
    return float(found)


def _changed(small: np.ndarray, empty: np.ndarray, room: int) -> np.ndarray:
    """How surely each spot isn't the empty tray, from 0 to 1, with `room` around it."""
    rim = np.ones(small.shape[:2], bool)
    rim[8:-8, 8:-8] = False
    # The light may have drifted a little since.
    light = np.median(small[rim], axis=0) / np.maximum(np.median(empty[rim], axis=0), 1.0)
    changed = np.abs(small - empty * light).max(axis=2)
    # Whether it changed counts, hardly by how much: a card's picture has bold spots.
    changed = np.clip((changed - 5.0 - 0.06 * empty.max(axis=2)) / 12.0, 0.0, 1.0).astype(np.float32)
    return cv2.copyMakeBorder(changed, room, room, room, room, cv2.BORDER_CONSTANT)


def _turned(changed: np.ndarray, turn: float) -> np.ndarray:
    high, wide = changed.shape
    return cv2.integral(cv2.warpAffine(
        changed, cv2.getRotationMatrix2D((wide / 2, high / 2), turn, 1.0), (wide, high)))


def _fits(
    total: np.ndarray, mid: tuple[float, float], w: int, h: int, dx: int, dy: int
) -> tuple[np.ndarray, int, int]:
    """How well a card of w by h fits at each place within dx and dy of the middle, and the first corner."""
    left, top = int(round(mid[0] - w / 2)) - dx, int(round(mid[1] - h / 2)) - dy
    inside = _sums(total, left, top, w, h, 2 * dx + 1, 2 * dy + 1)
    # Change just outside the card counts against a place.
    wider = _sums(total, left - _RIM, top - _RIM, w + 2 * _RIM, h + 2 * _RIM, 2 * dx + 1, 2 * dy + 1)
    return inside / (w * h) - (wider - inside) / (2 * _RIM * (w + h + 2 * _RIM)), left, top


def _sums(total: np.ndarray, left: int, top: int, w: int, h: int, across: int, down: int) -> np.ndarray:
    """What lies in a box of w by h, for every place of its corner from (left, top) on."""
    a = total[top : top + down, left : left + across]
    b = total[top : top + down, left + w : left + w + across]
    c = total[top + h : top + h + down, left : left + across]
    return total[top + h : top + h + down, left + w : left + w + across] - b - c + a


def _pair(line: np.ndarray, apart: int, mid: float, off: int) -> tuple[float, float]:
    """The middle between two edges `apart`, allowing for one pixel more or less."""
    line = np.maximum(line, np.maximum(np.roll(line, 1), np.roll(line, -1)))
    first = np.arange(max(0, int(mid - apart / 2) - off), min(len(line) - apart, int(mid - apart / 2) + off))
    # Both edges have to be there: one strong line, such as a picture frame, isn't a card.
    fits = np.minimum(line[first], line[first + apart]) + 0.25 * (line[first] + line[first + apart])
    i = int(fits.argmax())
    return float(first[i] + apart / 2), float(fits[i])


def cut(
    picture: np.ndarray, per_mm: float, spare: float = 0.0, empty: np.ndarray | None = None
) -> tuple[np.ndarray, float]:
    """The card alone, with `spare` mm round it, and how well its edges fitted."""
    x, y, turn, fit = find(picture, per_mm, empty)
    zoom = SHARP / per_mm
    size = (int((CARD[0] + 2 * spare) * SHARP), int((CARD[1] + 2 * spare) * SHARP))
    placed = cv2.getRotationMatrix2D((x, y), turn, zoom)
    placed[:, 2] += np.array(size) / 2 - (x, y)
    how = cv2.INTER_AREA if zoom < 1 else cv2.INTER_LINEAR
    return cv2.warpAffine(picture, placed, size, flags=how, borderMode=cv2.BORDER_REPLICATE), fit


# -- which way it lies --------------------------------------------------------------


@lru_cache(maxsize=1)
def _net() -> dict[str, np.ndarray]:
    with np.load(files("cardsorter").joinpath("facing.npz")) as learned:
        return {name: learned[name].astype(np.float32) for name in learned.files}


def _conv(x: np.ndarray, weights: np.ndarray, off: np.ndarray) -> np.ndarray:
    """Every second place of a small picture (channels, high, wide) against each filter, then no less than 0."""
    size = weights.shape[-1]
    parts = np.lib.stride_tricks.sliding_window_view(x, (size, size), axis=(1, 2))[:, ::2, ::2]
    channels, high, wide = parts.shape[:3]
    flat = parts.transpose(1, 2, 0, 3, 4).reshape(high * wide, channels * size * size)
    return np.maximum(flat @ weights.reshape(len(weights), -1).T + off, 0).T.reshape(-1, high, wide)


def _small(card: np.ndarray) -> np.ndarray:
    small = cv2.resize(card, SMALL, interpolation=cv2.INTER_AREA).astype(np.float32).transpose(2, 0, 1) / 255
    return (small - small.mean()) / (small.std(ddof=1) + 0.02)


def upright(card: np.ndarray) -> float:
    """Above zero is the right way up, below it upside down. Further from zero is surer."""
    n, x = _net(), _small(card)

    def score(x: np.ndarray) -> float:
        x = _conv(_conv(x, n["c1"], n["b1"]), n["c2"], n["b2"]).reshape(-1)
        return float((n["f2"] @ np.maximum(n["f1"] @ x + n["g1"], 0) + n["g2"])[0])

    return score(x) - score(x[:, ::-1, ::-1])


def like(card: np.ndarray, back: np.ndarray) -> float:
    """How much two cut-out cards look alike, whichever way up, from -1 to 1."""
    a, b = _small(card), _small(back)
    return float(max((a * b).mean(), (a * b[:, ::-1, ::-1]).mean()))


def plain(card: np.ndarray) -> bool:
    """Whether a back has too little on it to be known again. Faint ones don't even look like themselves, and
    with one even color, a card front of that color could pass for it."""
    small = cv2.resize(card, SMALL, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    return like(card, card) < 0.8 or float((small - small.mean(axis=(0, 1))).std()) < 0.05


def odd(trays: dict[int, np.ndarray]) -> list[int]:
    """Trays that seem to hold a card, going by what most of them look like. From what `Eye.rough` made."""
    usual = np.median(np.stack(list(trays.values())), axis=0).astype(np.float32)
    return [n for n, seen in trays.items() if _find_changed(seen.astype(np.float32), usual, 1.0)[3] >= _CARD_THERE]


class Eye:
    """One camera. `empty` holds `rough` pictures of each tray without a card, by tray number. `backs` are
    cut-outs of card backs, one for each kind the owner has: the check can't know a back it was never shown."""

    def __init__(self, per_mm: float, turn: int = cv2.ROTATE_90_COUNTERCLOCKWISE) -> None:
        """`turn` stands the picture up, with the edge that enters the tray first at the top."""
        self.per_mm, self._turn = per_mm, turn
        self.empty: dict[int, np.ndarray] = {}
        self.backs: list[np.ndarray] = []

    def at(self, per_mm: float, picture: np.ndarray) -> Eye:
        """The same camera with a better measured scale. `picture` is any photo it took."""
        eye = Eye(per_mm, self._turn)
        high, wide = self.standing(picture).shape[:2]
        size = (round(wide * _ROUGH / per_mm), round(high * _ROUGH / per_mm))
        eye.empty = {n: cv2.resize(seen, size, interpolation=cv2.INTER_LINEAR) for n, seen in self.empty.items()}
        eye.backs = self.backs
        return eye

    def measure(self, tray: int, picture: np.ndarray) -> float | None:
        """Pixels per mm, from a raw card in this tray."""
        return measure(self.standing(picture), self.per_mm, self.empty[tray].astype(np.float32))

    def standing(self, picture: np.ndarray) -> np.ndarray:
        return cv2.rotate(picture, self._turn)

    def learn_empty(self, tray: int, picture: np.ndarray) -> None:
        self.empty[tray] = self.rough(picture)

    def rough(self, picture: np.ndarray) -> np.ndarray:
        """What it remembers of an empty tray, small enough to keep one for every tray."""
        return np.clip(rough(self.standing(picture), self.per_mm).round(), 0, 255).astype(np.uint8)

    def learn_back(self, tray: int, picture: np.ndarray) -> None:
        self.backs.append(self._cut(tray, self.standing(picture))[0])

    def _cut(self, tray: int, standing: np.ndarray) -> tuple[np.ndarray, float]:
        return cut(standing, self.per_mm, empty=self.empty[tray].astype(np.float32))

    def card_in(self, tray: int, picture: np.ndarray) -> np.ndarray | None:
        card, fit = self._cut(tray, self.standing(picture))
        return card if fit >= _CARD_THERE else None

    def look(self, tray: int, picture: np.ndarray) -> Seen:
        """`picture` is RGB, as the camera gave it."""
        card, fit = self._cut(tray, self.standing(picture))
        if fit < _CARD_THERE:
            return Seen(Facing.EMPTY)
        if any(like(card, back) > _BACK for back in self.backs):
            return Seen(Facing.BACK, card)
        score = upright(card)
        facing = Facing.UP if score > _CLEAR else Facing.DOWN if score < -_CLEAR else Facing.UNSURE
        return Seen(facing, cv2.rotate(card, cv2.ROTATE_180) if score < 0 else card)


def as_picture(jpeg: bytes) -> np.ndarray:
    found = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR) if jpeg else None
    if found is None:
        raise ValueError("not a picture")
    return cv2.cvtColor(found, cv2.COLOR_BGR2RGB)


def as_jpeg(picture: np.ndarray) -> bytes:
    done, raw = cv2.imencode(".jpg", cv2.cvtColor(picture, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not done:
        raise ValueError("the picture could not be packed")
    return raw.tobytes()
