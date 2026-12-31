"""What lies in the bins, on disk, so that a power cut or a restart never mixes two piles."""

from __future__ import annotations

import json
import os
from pathlib import Path

from cardsorter.bins import Bins


class Memory:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._last: object = None
        #: The file is there but can't be read, so nobody knows what is in the bins.
        self.unsure = False
        self._was: dict = {}
        try:
            was = json.loads(self._path.read_text("utf-8"))
            self._was = {
                "piles": [str(p) for p in was["piles"]], "kind": str(was["kind"]),
                "bins": {
                    int(n): (None if b[0] is None else int(b[0]), int(b[1]), bool(b[2]))
                    for n, b in was["bins"].items()
                },
            }
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            self.unsure = True

    def left(self) -> list[int]:
        """Bins that still hold cards, as far as it knows."""
        return sorted(n for n, (_, count, full) in self._was.get("bins", {}).items() if count or full)

    def fits(self, piles: list[str], kind: str) -> bool:
        """Whether that sort can go on with the bins as they are."""
        if self.unsure:
            return False
        return not self.left() or (self._was["piles"], self._was["kind"]) == (piles, kind)

    def restore(self, bins: Bins) -> None:
        """They may have been emptied since, so the screen asks. Until then they count as they were."""
        for number in self.left():
            if number in bins.bins:
                bins.remember(number, *self._was["bins"][number])

    def save(self, piles: list[str], kind: str, bins: Bins) -> None:
        """Writing takes a moment, so counts go every 20 cards. A new pile, a first card or a full bin
        goes at once. The bin's own sensor still sees it filling up."""
        key = (kind, piles, [(b.pile, b.full, b.count > 0, b.count // 20) for b in bins.bins.values()])
        if key == self._last:
            return
        self._last = key
        now = {
            "piles": piles, "kind": kind,
            "bins": {str(n): [b.pile, b.count, b.full] for n, b in bins.bins.items()},
        }
        self._write(now)
        self._was = {**now, "bins": {n: (b.pile, b.count, b.full) for n, b in bins.bins.items()}}

    def emptied(self) -> None:
        self._last = None
        self._write({"piles": [], "kind": "", "bins": {}})
        self._was, self.unsure = {}, False

    def _write(self, what: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        new = self._path.with_suffix(".new")
        with open(new, "w", encoding="utf-8") as file:
            json.dump(what, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, self._path)
