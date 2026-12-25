"""Why a scan could not be settled, when there is a measured reason to give.

The limits come from replaying the 115 saved scans on 2026-12-22. Below them a scan
rarely succeeds, so the advice is worth following:

  sharpness < 40   2 of 70 confident scans, 8 of 41 unsure ones
  brightness < 90  0 of 70 confident scans, 2 of 41 unsure ones, 2 of 4 not found

Glare was measured too and separated nothing, so it is never blamed.
"""

from __future__ import annotations

from typing import Literal

import cv2
import numpy as np
from PIL import Image

# "unread": the picture fits one card, but neither its name nor its number could be read.
Reason = Literal["lookalikes", "blurry", "dark", "unread"]

MIN_SHARPNESS = 40.0
MIN_BRIGHTNESS = 90.0
# Both numbers depend on the size they are measured at.
_SIZE = (600, 825)


def photo_problem(image: Image.Image, *, is_card: bool = True) -> Reason | None:
    """`is_card=False` for a whole photo with no card found in it: how sharp the table
    is says nothing, so only the light is judged."""
    gray = cv2.cvtColor(np.asarray(image.convert("RGB").resize(_SIZE)), cv2.COLOR_RGB2GRAY)
    if float(gray.mean()) < MIN_BRIGHTNESS:
        return "dark"
    if is_card and float(cv2.Laplacian(gray, cv2.CV_64F).var()) < MIN_SHARPNESS:
        return "blurry"
    return None


def explain(status: str, problem: str | None, names: list[str]) -> str | None:
    """The reason to show. `names` are the candidates' names, best match first."""
    if status == "confident":
        return None
    # Versions of one card: a better photo may not help, reading the number will.
    if problem != "unread" and status == "ambiguous" and len(names) > 1 and names[0] == names[1]:
        return "lookalikes"
    return problem
