"""What to do with a scan the first look could not settle.

The first look needs a clean card outline and judges by overall likeness. This one lines
the photo up with the official pictures of the likely cards, then reads the number and
the name exactly where they must be.

Measured on the 119 saved scans (2026-12-25), 52 of them with a known answer:

- The right card had the most points on all 51 whose saved answer is right. On the 52nd
  the photo shows the matched card, not the saved one.
- With the right card taken out of the list, the best wrong one reached 198 points, but
  the next was then close behind (167). None had 120 points and twice the next.
- A Japanese copy reached 151 points against the English picture: same art, other card,
  other price. So a picture match alone is never enough; the number or the English name
  must be read too.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace

from PIL import Image

from cardplatform.recognition.geometry import Match
from cardplatform.recognition.ocr import normalize_collector_number
from cardplatform.recognition.title import shows_name
from cardplatform.recognition.types import OcrReading

# Enough points to be sure of the picture.
CLEAR_POINTS = 120
# Enough to be worth showing first, and to let a printed number decide.
LIKELY_POINTS = 60
# Another card with more than this share of the points has (nearly) the same picture.
ALIKE_SHARE = 0.5


@dataclass(frozen=True)
class Facts:
    """What the catalog says about a card."""

    name: str
    number: str
    printed_total: int | None
    # The promo code printed on the card, where the catalog keeps only its number.
    promo_code: str | None = None


@dataclass(frozen=True)
class SecondLook:
    # Set only when the card is certain.
    card_id: str | None
    # Cards whose picture fits, best first.
    likely: tuple[str, ...]
    reading: OcrReading
    crop: Image.Image
    # Only one card has this picture, but nothing printed on it confirmed it.
    unread: bool = False


_PROMO_CODE = re.compile(r"(SWSH|HGSS|SVP|SM|XY|BW|DP)(?:EN)?(\d{2,3})")


def _promo_code(reading: OcrReading) -> str | None:
    """A promo code standing by itself, such as SWSH241 or SVP EN 115."""
    for text in reading.raw_regions:
        found = _PROMO_CODE.fullmatch(text.upper().replace(" ", ""))
        if found:
            return normalize_collector_number("".join(found.groups()))
    return None


def _is_number_of(facts: Facts, reading: OcrReading) -> bool:
    code = _promo_code(reading)
    if code is not None:
        return normalize_collector_number(facts.promo_code or facts.number) == code
    if normalize_collector_number(facts.number) != normalize_collector_number(
        reading.collector_number
    ):
        return False
    total = normalize_collector_number(reading.printed_total)
    return total is None or facts.printed_total is None or total == str(facts.printed_total)


def _is_spelled_out(facts: Facts, reading: OcrReading) -> bool:
    """Whether this card's own 'number/total' is in the text, allowing for how it gets
    misread: the slash as a 7, 1 or I, the set code stuck to the front, and the rarity
    circle read as a 0 at the end. Both numbers must be there."""
    number = normalize_collector_number(facts.number)
    if not number or not number[0].isdigit() or not facts.printed_total:
        return False
    pattern = re.compile(rf"(?<!\d)0*{re.escape(number)}[/71I|]0*{facts.printed_total}[0O]?(?!\d)")
    return any(pattern.search(text.upper().replace(" ", "")) for text in reading.raw_regions)


def decide(
    matches: list[Match],
    facts: Mapping[str, Facts],
    crop: Image.Image,
    reader,
    namesakes: Callable[[str], list[Facts]],
) -> SecondLook:
    """`matches` has the most points first and at least LIKELY_POINTS on the first.
    `namesakes` gives every card in the catalog with a name."""
    best = matches[0]
    likely = [m.card_id for m in matches if m.points >= LIKELY_POINTS]
    alike = [m.card_id for m in matches if m.points > ALIKE_SHARE * best.points]
    reading = reader.read(crop)

    def answer(card_id: str | None) -> SecondLook:
        order = ([card_id] if card_id else []) + [i for i in likely if i != card_id]
        return SecondLook(card_id, tuple(order), reading, crop)

    spelled = [i for i in alike if _is_spelled_out(facts[i], reading)]
    if len(spelled) == 1:
        return answer(spelled[0])

    if reading.collector_number is not None or _promo_code(reading) is not None:
        numbered = [i for i in alike if _is_number_of(facts[i], reading)]
        if len(numbered) == 1:
            return answer(numbered[0])
        # The number belongs to another version of this card that is not on the list.
        # A number no version has is a misreading, and is ignored.
        if not numbered and any(
            _is_number_of(other, reading) for other in namesakes(facts[best.card_id].name)
        ):
            return answer(None)

    if len(alike) == 1 and best.points >= CLEAR_POINTS:
        if shows_name(reader.read_title(crop), facts[best.card_id].name):
            return answer(best.card_id)
        return replace(answer(None), unread=True)
    return answer(None)


def windows(width: int, height: int) -> Iterator[tuple[int, int, int, int]]:
    """Card-shaped areas to try when no outline was found, large to small."""
    for share in (0.95, 0.8, 0.68, 0.56):
        tall = min(height, width * 1.4) * share
        wide = tall / 1.4
        for right in (0.3, 1.0, 1.7):
            for down in (0.3, 1.0, 1.7):
                left, top = (width - wide) / 2 * right, (height - tall) / 2 * down
                yield int(left), int(top), int(left + wide), int(top + tall)
