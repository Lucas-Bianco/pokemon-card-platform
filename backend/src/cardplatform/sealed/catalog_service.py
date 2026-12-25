"""Sealed-product catalog service (Phase A, roadmap row 09).

Read-only browse/search over the curated `sealed_products` table + an idempotent
seed hook (`ensure_seed`) called once on empty-table startup.

Sacred constraints held:
- `search` uses `func.lower(...).like(...)` — NEVER `ilike` (SQLite
  portability; the project's standing rule).
- `ensure_seed` is INSERT-only-skip-existing: it never deletes or updates a row
  (never-delete discipline; the catalog is reference data the user may have
  edited — a re-run must not clobber their changes).
- Read paths are pure DB reads; no `data/` writes from routes. The only write is
  the startup seed, and only when the table is empty.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session

from cardplatform.db.models import SealedProduct

# Allowed enum-ish values for route validation (kept here so the service + the
# routes share one source of truth; NOT enforced at the column level — the column
# is free-text so a future community sync can introduce a new tag without a
# migration; the route 422s on unknown values for v1).
PRODUCT_TYPES: tuple[str, ...] = (
    "booster_pack",
    "booster_box",
    "etb",
    "collection_box",
    "tin",
    "premium_bundle",
    "blister",
    "deck",
    "case",
    "other",
)
PRINT_STATUSES: tuple[str, ...] = ("in_print", "out_of_print", "unknown")


# What people type, and how TCGplayer spells it.
_SHORT = {
    "etb": "elite trainer box", "upc": "ultra premium collection", "pc": "pokemon center",
    "spc": "super premium collection", "bb": "booster box",
}  # fmt: skip


def _words(query: str | None) -> list[str]:
    """Lower case, no accents or punctuation; "&" and "and" are dropped because sets use either."""
    text = unicodedata.normalize("NFKD", (query or "").lower())
    words = re.findall(r"[a-z0-9.]+", re.sub(r"['\u2019\u0300-\u036f]", "", text))
    spelled = " ".join(_SHORT.get(w, w) for w in words).split()
    return [w for w in spelled if w != "and"]


def _plain(text: Any) -> ColumnElement[str]:
    """The same clean-up as `_words`, done by the database (SQLite's lower() is ASCII only)."""
    out = func.lower(text)
    for old, new in (("\u00e9", "e"), ("\u00c9", "e"), ("'", ""), ("\u2019", ""), ("-", " "),
                     (" & ", " "), (" and ", " "), (":", "")):  # fmt: skip
        out = func.replace(out, old, new)
    return out


class SealedCatalogService:
    """Browse/search the sealed-product reference catalog.

    Constructed per-request with the caller's session. `ensure_seed` is the one
    write path (startup-only, idempotent).
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    # ---- read paths ----

    def count(self) -> int:
        """Total rows in the catalog (used by the empty-seed check)."""
        return self.session.scalar(select(func.count()).select_from(SealedProduct)) or 0

    def search(
        self,
        *,
        query: str | None = None,
        product_type: str | None = None,
        print_status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[SealedProduct]:
        """Products that match, newest first. With a query, names that start with it as typed
        come first, then names that contain it, then the rest, with wholesale cases last."""
        stmt = self._matching(query, product_type, print_status)
        phrase = " ".join(_words(query))
        if phrase:
            name = _plain(SealedProduct.name)
            stmt = stmt.order_by(
                (SealedProduct.product_type == "case").asc(),
                name.like(f"{phrase}%").desc(),
                name.like(f"%{phrase}%").desc(),
            )
        stmt = stmt.order_by(
            SealedProduct.released_at.desc().nullslast(),
            SealedProduct.tcgplayer_id.desc().nullslast(),
            SealedProduct.name.asc(),
        )
        return list(self.session.scalars(stmt.limit(limit).offset(offset)).all())

    def total(
        self,
        *,
        query: str | None = None,
        product_type: str | None = None,
        print_status: str | None = None,
    ) -> int:
        found = self._matching(query, product_type, print_status).subquery()
        return self.session.scalar(select(func.count()).select_from(found)) or 0

    def named_in(self, text: str) -> list[SealedProduct]:
        """Products whose whole name appears in `text`, such as a listing title."""
        name = func.lower(SealedProduct.name)
        return list(self.session.scalars(
            select(SealedProduct).where(func.instr(text.lower(), name) > 0)
        ).all())  # fmt: skip

    def _matching(
        self, query: str | None, product_type: str | None, print_status: str | None
    ) -> Select[tuple[SealedProduct]]:
        """Every word must be somewhere in the name, set or era."""
        stmt = select(SealedProduct)
        # The 24 starter rows are only a stand-in until the full list has been fetched.
        if self.session.scalar(
            select(SealedProduct.slug).where(SealedProduct.tcgplayer_id.is_not(None)).limit(1)
        ):
            stmt = stmt.where(SealedProduct.tcgplayer_id.is_not(None))
        text = _plain(
            "pokemon " + SealedProduct.name + " " + func.coalesce(SealedProduct.set_name, "")
            + " " + func.coalesce(SealedProduct.era, "")
        )  # fmt: skip
        for word in _words(query):
            stmt = stmt.where(text.like(f"%{word}%"))
        if product_type:
            stmt = stmt.where(SealedProduct.product_type == product_type)
        if print_status:
            stmt = stmt.where(SealedProduct.print_status == print_status)
        return stmt

    def get(self, slug: str) -> SealedProduct:
        """Fetch one product by slug. Raises LookupError if unknown (route → 404)."""
        product = self.session.get(SealedProduct, slug)
        if product is None:
            raise LookupError(slug)
        return product

    # ---- seed hook ----

    def ensure_seed(self, products: Iterable[dict[str, Any]]) -> int:
        """Idempotent bulk insert: INSERT only rows whose slug is not already
        present; skip existing. NEVER deletes or updates (never-delete discipline).

        Returns the number of rows actually inserted (0 on a re-run against a
        table that already has these slugs).
        """
        inserted = 0
        for row in products:
            slug = row.get("slug")
            if not slug:
                continue
            if self.session.get(SealedProduct, slug) is not None:
                continue
            self.session.add(
                SealedProduct(
                    slug=slug,
                    name=row["name"],
                    era=row.get("era"),
                    product_type=row["product_type"],
                    msrp=row.get("msrp"),
                    msrp_currency=row.get("msrp_currency", "USD"),
                    print_status=row.get("print_status", "unknown"),
                    source_url=row.get("source_url"),
                    image_url=row.get("image_url"),
                    released_at=row.get("released_at"),
                    source=row.get("source", "manual"),
                )
            )
            inserted += 1
        if inserted:
            self.session.commit()
        return inserted