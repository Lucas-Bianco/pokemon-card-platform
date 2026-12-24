"""Updates the price of every card you own, want or watch, one card at a time.

The backup source fails often and backs off, so a whole collection can take minutes. It runs in a thread on the server: closing the app does not stop it.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from cardplatform.db.models import CollectionItem, WantItem, Watch
from cardplatform.prices.provider import PriceProvider
from cardplatform.prices.service import PriceService

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RefreshStatus:
    running: bool = False
    total: int = 0
    done: int = 0
    #: Cards that got a price newer than the one we had.
    updated: int = 0
    #: Cards the source would not answer for. Their old price stays.
    failed: int = 0


class PriceRefresher:
    def __init__(
        self,
        open_session: Callable[[], AbstractContextManager[Session]],
        make_provider: Callable[[], PriceProvider],
    ) -> None:
        self._open_session = open_session
        self._make_provider = make_provider
        self._lock = threading.Lock()
        self._status = RefreshStatus()
        self._thread: threading.Thread | None = None

    @property
    def status(self) -> RefreshStatus:
        return self._status

    def start(self) -> RefreshStatus:
        """Begin an update, or report on the one already going."""
        with self._lock:
            if not self._status.running:
                self._status = RefreshStatus(running=True)
                self._thread = threading.Thread(target=self._run, name="price-refresh", daemon=True)
                self._thread.start()
            return self._status

    def wait(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        try:
            provider = self._make_provider()
            with self._open_session() as session:
                ids = {
                    card_id
                    for column in (CollectionItem.card_id, WantItem.card_id, Watch.card_id)
                    for card_id in session.scalars(select(column)).all()
                }
                card_ids = sorted(i for i in ids if i)
            self._status = replace(self._status, total=len(card_ids))
            for card_id in card_ids:
                written, failed = self._refresh(card_id, provider)
                s = self._status
                self._status = replace(
                    s, done=s.done + 1, updated=s.updated + bool(written), failed=s.failed + failed
                )
        except Exception:
            log.exception("price update stopped early")
            s = self._status
            self._status = replace(s, failed=s.failed + s.total - s.done)
        finally:
            self._status = replace(self._status, running=False)

    def _refresh(self, card_id: str, provider: PriceProvider) -> tuple[int, bool]:
        # A session per card, so nothing is held open while the source is slow and one
        # bad card cannot spoil the rest.
        try:
            with self._open_session() as session:
                written = PriceService(session, provider).refresh_card(card_id)
            return written, bool(getattr(provider, "gave_up", False))
        except Exception:
            log.warning("price update failed for %s", card_id, exc_info=True)
            return 0, True
