import numpy as np
import pytest
from PIL import Image

from cardplatform.recognition.advice import explain, photo_problem


def noise(low, high):
    rng = np.random.default_rng(1)
    return Image.fromarray(rng.integers(low, high, (825, 600, 3), dtype="uint8"))


def test_photo_problems():
    assert photo_problem(noise(80, 250)) is None
    assert photo_problem(noise(0, 60)) == "dark"
    flat = Image.new("RGB", (600, 825), (170, 170, 170))
    assert photo_problem(flat) == "blurry"
    # A smooth table is not a blurry photo.
    assert photo_problem(flat, is_card=False) is None


@pytest.mark.parametrize(
    "status, problem, names, reason",
    [
        ("confident", "blurry", ["A", "A"], None),
        ("ambiguous", "blurry", ["A", "A", "B"], "lookalikes"),
        ("ambiguous", "blurry", ["A", "B", "A"], "blurry"),
        ("ambiguous", None, ["A", "B"], None),
        ("ambiguous", None, [], None),
        ("ambiguous", "unread", ["A", "A"], "unread"),
        ("not_found", "dark", ["A", "A"], "dark"),
    ],
)
def test_explain(status, problem, names, reason):
    assert explain(status, problem, names) == reason
