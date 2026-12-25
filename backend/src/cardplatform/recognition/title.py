"""Is this the name printed at the top of the card?

Used only to confirm a card already picked by its picture. A Japanese copy has the same
picture as the English one but another price, and the name is what gives it away.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# The name sits in this top part of a flattened card, on every era's layout.
TITLE_REGION = (0.0, 0.2)
# One wrong letter in eight. At 0.8, "Igglybuff" passed for "Jigglypuff".
_ALIKE = 0.87
# Printed as a logo, not as letters, so it is rarely read.
_LOGO = re.compile(r"[\s-]+(ex|gx|v|vmax|vstar|v-union|break|lv\.x|legend|star|★|δ)$", re.IGNORECASE)


def _letters(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", plain.lower())


def shows_name(texts: tuple[str, ...], name: str) -> bool:
    """`texts` are the pieces read off the title area, in any order."""
    wanted = _letters(_LOGO.sub("", name.strip()))
    if len(wanted) < 3:
        return False
    pieces = [piece for piece in map(_letters, texts) if piece]
    # A long name is often read as two pieces, and not always the left one first.
    joined = [a + b for a in pieces for b in pieces if a is not b]
    return any(_contains(text, wanted) for text in pieces + joined)


def _contains(text: str, wanted: str) -> bool:
    if wanted in text:
        return True
    size = len(wanted)
    # Short names get no slack: "Mew" is one letter away from too many other words.
    if size < 5 or len(text) < size - 1:
        return False
    return any(
        SequenceMatcher(None, wanted, text[i : i + size], autojunk=False).ratio() >= _ALIKE
        for i in range(max(1, len(text) - size + 1))
    )
