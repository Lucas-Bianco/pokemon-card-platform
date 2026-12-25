"""The second look: line the photo up with the official pictures, then read the card."""

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw

from cardplatform.config import Settings
from cardplatform.db.models import Card, CardSet
from cardplatform.recognition.geometry import CardVerifier, Match, flatten
from cardplatform.recognition.second_look import Facts, decide, windows
from cardplatform.recognition.service import RecognitionService
from cardplatform.recognition.title import shows_name
from cardplatform.recognition.types import Candidate, OcrReading


def picture(seed: int) -> Image.Image:
    """A made-up card face with plenty of detail to match on."""
    dice = np.random.default_rng(seed)
    card = Image.new("RGB", (240, 330), tuple(int(v) for v in dice.integers(60, 200, 3)))
    draw = ImageDraw.Draw(card)
    for _ in range(160):
        x, y = int(dice.integers(0, 230)), int(dice.integers(0, 320))
        w, h = (int(v) for v in dice.integers(4, 30, 2))
        draw.rectangle((x, y, x + w, y + h), fill=tuple(int(v) for v in dice.integers(0, 255, 3)))
    return card


def photo_of(card: Image.Image, turned: bool = False) -> tuple[Image.Image, np.ndarray]:
    """The card on a table, a little tilted. Also returns where its corners went."""
    corners = np.float32([[180, 150], [620, 190], [600, 800], [150, 760]])
    if turned:
        corners = np.roll(corners, 2, axis=0)
    w, h = card.size
    placed = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), corners)
    warped = cv2.warpPerspective(
        np.asarray(card), placed, (800, 1000), borderValue=(90, 80, 70), flags=cv2.INTER_CUBIC
    )
    return Image.fromarray(warped), corners


@pytest.fixture
def pictures(tmp_path):
    settings = Settings(data_dir=tmp_path)
    settings.reference_image_dir.mkdir(parents=True)
    for i, card_id in enumerate(("a-1", "a-2", "a-3")):
        picture(i).save(settings.reference_image_dir / f"{card_id}.png")
    return settings


# --- lining up ---------------------------------------------------------------


@pytest.mark.parametrize("turned", [False, True])
def test_the_right_picture_wins_and_says_where_the_card_is(pictures, turned):
    photo, corners = photo_of(picture(1), turned)

    matches = CardVerifier(pictures).compare(photo, ["a-1", "a-2", "a-3"])

    assert matches[0].card_id == "a-2"
    assert matches[0].points > 5 * max(1, matches[1].points)
    assert np.abs(matches[0].corners - corners).max() < 8


def test_an_upside_down_card_comes_out_the_right_way_up(pictures):
    photo, _ = photo_of(picture(1), turned=True)
    best = CardVerifier(pictures).compare(photo, ["a-2"])[0]

    flat = np.asarray(flatten(photo, best.corners, (240, 330)), dtype=float)

    original = np.asarray(picture(1), dtype=float)
    assert np.abs(flat - original).mean() < 0.5 * np.abs(flat[::-1, ::-1] - original).mean()


def test_a_card_without_a_picture_scores_nothing(pictures):
    verifier = CardVerifier(pictures)
    photo, _ = photo_of(picture(1))

    assert verifier.compare(photo, ["gone-1"]) == [Match("gone-1", 0)]
    assert not verifier.has_picture("gone-1")
    assert verifier.has_picture("a-1")


def test_an_empty_photo_matches_nothing(pictures):
    blank = Image.new("RGB", (800, 1000), (128, 128, 128))
    assert CardVerifier(pictures).compare(blank, ["a-1"])[0].points == 0


# --- the name ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("texts", "name"),
    [
        (("BASIC", "Larvitar", "70", "HP"), "Larvitar"),
        (("GuzzlordGx", "P210"), "Guzzlord-GX"),
        (("Supporter", "Training", "Black Belt's"), "Black Belt's Training"),
        (("Stevens Metagross", "340"), "Steven's Metagross ex"),
        (("Pokemon Center",), "Pokémon Center"),
        (("Dragonitel", "180HP"), "Dragonite-EX"),
    ],
)
def test_the_printed_name_is_recognised(texts, name):
    assert shows_name(texts, name)


@pytest.mark.parametrize(
    ("texts", "name"),
    [
        ((), "Crustle"),
        (("STAGE1", "130"), "Crustle"),
        # Real photo of a Japanese copy: the name came out as nonsense.
        (("イワパレス", "130"), "Crustle"),
        (("Igglybuff", "30 HP"), "Jigglypuff"),
        (("Mow",), "Mew"),
    ],
)
def test_another_name_is_not(texts, name):
    assert not shows_name(texts, name)


# --- deciding ----------------------------------------------------------------

FACTS = {
    "a-1": Facts("Pikachu", "58", 102),
    "b-2": Facts("Pikachu", "87", 130),
    "c-3": Facts("Crustle", "183", 182),
    "d-15": Facts("Thwackey", "15", 167),
    "svp-115": Facts("Thwackey", "115", 102, "SVP115"),
    "swshp-241": Facts("Gengar", "SWSH241", 304),
    "e-66": Facts("Gengar", "66", 196),
}
CROP = Image.new("RGB", (60, 84))


class Reader:
    def __init__(self, number=None, total=None, title=(), text=()):
        self.reading = OcrReading(number, total, raw_regions=tuple(text))
        self.title = tuple(title)

    def read(self, _image):
        return self.reading

    def read_title(self, _image):
        return self.title


def settle(matches, reader):
    return decide(
        [Match(i, n) for i, n in matches],
        FACTS,
        CROP,
        reader,
        lambda name: [f for f in FACTS.values() if f.name == name],
    )


def test_a_clear_picture_and_its_name_settle_it():
    look = settle([("c-3", 300), ("a-1", 20)], Reader(title=["Crustle"]))
    assert look.card_id == "c-3"


def test_a_picture_alone_does_not():
    """A Japanese copy has the same picture, and another price."""
    look = settle([("c-3", 300), ("a-1", 20)], Reader())
    assert look.card_id is None
    assert look.unread
    assert look.likely == ("c-3",)


def test_the_number_tells_two_cards_with_one_picture_apart():
    look = settle([("a-1", 300), ("b-2", 280)], Reader(number="087", total="130"))
    assert look.card_id == "b-2"
    assert look.likely == ("b-2", "a-1")


def test_the_same_picture_twice_and_no_number_stays_a_question():
    look = settle([("a-1", 300), ("b-2", 280)], Reader(title=["Pikachu"]))
    assert look.card_id is None
    assert look.likely == ("a-1", "b-2")


@pytest.mark.parametrize("text", ["877130", "0871130", "GEW087/130", "87/1300", "087 / 130"])
def test_a_misread_slash_or_a_stuck_set_code_still_gives_the_number(text):
    look = settle([("a-1", 300), ("b-2", 280)], Reader(text=["retreat", text]))
    assert look.card_id == "b-2"


@pytest.mark.parametrize("text", ["87", "130", "187/130", "87/1309", "7130"])
def test_half_a_number_or_a_longer_one_does_not(text):
    assert settle([("a-1", 300), ("b-2", 280)], Reader(text=[text])).card_id is None


def test_a_promo_code_is_not_the_set_card_with_the_same_picture():
    read = Reader(number="SVP115", text=["SVP115"], title=["Thwackey"])
    assert settle([("d-15", 300)], read).card_id is None
    assert settle([("d-15", 300), ("svp-115", 280)], read).card_id == "svp-115"


def test_a_long_promo_code_counts_too():
    read = Reader(text=["SWSH241"], title=["Gengar"])
    assert settle([("e-66", 300)], read).card_id is None
    assert settle([("e-66", 300), ("swshp-241", 280)], read).card_id == "swshp-241"


def test_a_number_with_the_wrong_total_does_not_count():
    look = settle([("a-1", 300), ("b-2", 280)], Reader(number="87", total="102"))
    assert look.card_id is None


def test_the_number_of_a_version_not_on_the_list_stops_it():
    look = settle([("a-1", 300)], Reader(number="87", total="130", title=["Pikachu"]))
    assert look.card_id is None


def test_a_number_no_version_has_is_a_misreading():
    look = settle([("a-1", 300)], Reader(number="53", total="102", title=["Pikachu"]))
    assert look.card_id == "a-1"


def test_few_points_need_the_number():
    assert settle([("a-1", 80)], Reader(title=["Pikachu"])).card_id is None
    assert settle([("a-1", 80)], Reader(number="58", total="102")).card_id == "a-1"


def test_the_areas_to_try_stay_inside_the_photo():
    for size in ((800, 1120), (1080, 1920), (1920, 1080)):
        for left, top, right, bottom in windows(*size):
            assert 0 <= left < right <= size[0]
            assert 0 <= top < bottom <= size[1]


# --- the whole way through ---------------------------------------------------


class Encoder:
    def embed(self, _image):
        return np.zeros(4, dtype=np.float32)

    def embed_many(self, images):
        return np.zeros((len(images), 4), dtype=np.float32)


class Index:
    def __init__(self, *found):
        self.found = [Candidate(i, s) for i, s in found]

    def search(self, _vector, top_k):
        return self.found[:top_k]


@pytest.fixture
def scan(db, pictures):
    db.add(CardSet(id="a", name="A", series="A", printed_total=100))
    for n, name in enumerate(("Pikachu", "Crustle", "Mew"), start=1):
        db.add(Card(id=f"a-{n}", set_id="a", name=name, number=str(n)))
    db.commit()

    def run(photo, found, reader, **kwargs):
        service = RecognitionService(
            db, Encoder(), Index(*found), reader, pictures, verifier=CardVerifier(pictures)
        )
        return service.recognize(photo, **kwargs)[0]

    return run


def test_the_right_card_wins_over_a_better_looking_one(scan):
    photo, _ = photo_of(picture(1))
    result = scan(photo, [("a-1", 0.80), ("a-2", 0.79)], Reader(title=["Crustle"]))

    assert (result.status, result.card_id) == ("confident", "a-2")
    assert result.candidates[0].card_id == "a-2"
    assert result.rectified_path is not None


def test_a_card_found_without_an_outline(scan, monkeypatch):
    monkeypatch.setattr("cardplatform.recognition.service.detect_candidates", lambda _image: [])
    photo, _ = photo_of(picture(1))
    result = scan(photo, [("a-1", 0.8), ("a-2", 0.7)], Reader(title=["Crustle"]))

    assert (result.status, result.card_id) == ("confident", "a-2")


def test_likeness_alone_becomes_a_question(scan):
    """A clear visual winner whose picture does not fit was answered confidently before."""
    photo, _ = photo_of(picture(9))
    result = scan(photo, [("a-1", 0.9), ("a-2", 0.5)], Reader())

    assert result.status == "ambiguous"
    assert result.card_id is None
    assert result.candidates[0].card_id == "a-1"


def test_no_card_at_all_is_still_not_found(scan, monkeypatch):
    monkeypatch.setattr("cardplatform.recognition.service.detect_candidates", lambda _image: [])
    blank = Image.new("RGB", (800, 1000), (128, 128, 128))
    assert scan(blank, [("a-1", 0.4)], Reader()).status == "not_found"


def test_a_card_whose_official_picture_is_missing_keeps_its_first_answer(scan, pictures):
    (pictures.reference_image_dir / "a-1.png").unlink()
    photo, _ = photo_of(picture(9))
    assert scan(photo, [("a-1", 0.9), ("a-2", 0.5)], Reader()).card_id == "a-1"


def test_a_cropped_card_gets_the_second_look_too(scan):
    result = scan(
        picture(1).resize((600, 825)),
        [("a-1", 0.80), ("a-2", 0.79)],
        Reader(title=["Crustle"]),
        rectify=False,
    )
    assert result.card_id == "a-2"
