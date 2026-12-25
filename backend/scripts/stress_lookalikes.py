"""Tries to fool the recogniser with cards that look like other cards.

Takes the large official pictures of promo cards (reprints and shared artwork are common
there), turns each into a poor photo, and scans it. Every other card is hidden from the
search first, as if the app had never heard of it: then the only right answer is "not
sure". The photos come from official pictures, so this measures how easily the app is
fooled, not how well it copes with real cameras.

Run several at once: --part 1/3, 2/3, 3/3.
"""

from __future__ import annotations

import argparse
import io
import random
from urllib.parse import unquote

import cv2
import numpy as np
from PIL import Image

from cardplatform.db.models import Card
from cardplatform.db.session import Database
from cardplatform.recognition.encoder import CardEncoder
from cardplatform.recognition.geometry import CardVerifier
from cardplatform.recognition.index import CardIndex
from cardplatform.recognition.ocr import CollectorNumberReader
from cardplatform.recognition.service import RecognitionService


class Hiding:
    """The index without one card."""

    def __init__(self, index: CardIndex) -> None:
        self.index = index
        self.hidden: str | None = None

    def search(self, vector, top_k):
        found = self.index.search(vector, top_k=top_k + 1)
        return [c for c in found if c.card_id != self.hidden][:top_k]


def poor_photo(card: Image.Image, dice: random.Random) -> Image.Image:
    """The card on a cluttered table: tilted, a little blurred, with a streak of glare."""
    noise = np.random.default_rng(dice.randrange(10**6))
    table = cv2.resize(noise.integers(20, 150, (14, 10, 3), dtype=np.uint8), (800, 1120))
    h, w = card.height, card.width
    tall = 1120 * dice.uniform(0.62, 0.85)
    wide, x, y = tall / 1.4, dice.uniform(30, 90), dice.uniform(40, 140)
    corners = np.float32([[x, y], [x + wide, y], [x + wide, y + tall], [x, y + tall]])
    corners += np.float32([[dice.uniform(-28, 28), dice.uniform(-28, 28)] for _ in range(4)])
    placed = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), corners)
    warped = cv2.warpPerspective(np.asarray(card), placed, (800, 1120), flags=cv2.INTER_AREA)
    mask = cv2.warpPerspective(np.ones((h, w), np.float32), placed, (800, 1120))[..., None]
    photo = warped * mask + table * (1 - mask)
    streak = np.zeros((1120, 800), np.float32)
    at = dice.randint(200, 900)
    cv2.line(streak, (0, at), (800, at - 300), 1.0, dice.randint(30, 90))
    photo += cv2.GaussianBlur(streak, (0, 0), 25)[..., None] * dice.uniform(30, 110)
    photo = cv2.GaussianBlur(photo * dice.uniform(0.6, 1.05), (0, 0), dice.uniform(0.6, 1.5))
    photo += noise.normal(0, 5, photo.shape)
    out = io.BytesIO()
    Image.fromarray(photo.clip(0, 255).astype(np.uint8)).save(out, "JPEG", quality=80)
    return Image.open(out).convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cards", type=int, default=210)
    parser.add_argument("--part", default="1/1")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--first-look-only", action="store_true")
    args = parser.parse_args()
    part, parts = (int(n) for n in args.part.split("/"))

    database = Database()
    files = sorted((database.settings.data_dir / "reference_images_hires").glob("*.png"))
    files = random.Random(args.seed).sample(files, min(args.cards, len(files)))
    index = Hiding(CardIndex(database.settings).load())
    counts = {True: [0, 0, 0], False: [0, 0, 0]}
    with database.session() as session:
        service = RecognitionService(
            session,
            CardEncoder(database.settings),
            index,
            CollectorNumberReader(),
            verifier=None if args.first_look_only else CardVerifier(database.settings),
        )
        service.persist_crops = False
        for i, path in list(enumerate(files))[part - 1 :: parts]:
            card_id = unquote(path.stem)
            hide = i % 2 == 1
            index.hidden = card_id if hide else None
            with Image.open(path) as picture:
                photo = poor_photo(picture.convert("RGB"), random.Random(i))
            result, _ = service.recognize(photo)
            slot = 1 if result.status != "confident" else 0 if result.card_id == card_id else 2
            counts[hide][slot] += 1
            if slot == 2:
                names = [session.get(Card, c).name for c in (card_id, result.card_id)]
                print(f"FOOLED{' (hidden)' if hide else ''}: {card_id} {names[0]} -> "
                      f"{result.card_id} {names[1]}, read {result.ocr.collector_number}")
    for hide, (right, unsure, wrong) in counts.items():
        print(f"{'hidden' if hide else 'known'}: right {right}, unsure {unsure}, wrong {wrong}")


if __name__ == "__main__":
    main()
