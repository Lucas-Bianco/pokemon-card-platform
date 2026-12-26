"""Once a day, while the app is running: update prices, and back up if anything changed.

Both catch up after the PC has been off. Off unless CARDPLATFORM_DAILY_JOBS=true.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime

from cardplatform.backup import create_backup, list_backups
from cardplatform.config import Settings
from cardplatform.prices.refresher import PriceRefresher

log = logging.getLogger(__name__)

# What a sync or an update can fetch again, so a change here alone is not worth a copy.
_NOT_YOURS = {
    "cards", "card_sets", "price_snapshots", "catalog_prices", "graded_price_snapshots", "listing_snapshots",
    "sealed_products", "push_subscriptions", "sqlite_sequence",
}  # fmt: skip
_AT_LEAST_EVERY_DAYS = 7


@dataclass(frozen=True)
class DailyState:
    prices_on: str | None = None
    sealed_on: str | None = None
    backup_checked_on: str | None = None
    #: What the last automatic backup held, to tell whether anything changed since.
    backed_up: str | None = None


class DailyJobs:
    def __init__(
        self,
        settings: Settings,
        refresher: Callable[[], PriceRefresher],
        sealed: Callable[[], bool] = lambda: True,
    ) -> None:
        self.settings = settings
        self._update_sealed = sealed
        self._refresher = refresher
        self._path = settings.data_dir / "daily-jobs.json"

    def run_due(self, now: datetime | None = None) -> None:
        now = now or datetime.now()
        today = now.date().isoformat()
        for due, job in (
            (lambda s: s.prices_on != today, self._prices),
            (lambda s: s.sealed_on != today, self._sealed),
            (lambda s: s.backup_checked_on != today, self._backup),
        ):
            state = self._load()
            if due(state):
                try:
                    self._save(job(state, now))
                except Exception:
                    log.warning("daily job failed; it is tried again soon", exc_info=True)

    def _prices(self, state: DailyState, now: datetime) -> DailyState:
        refresher = self._refresher()
        refresher.start()
        refresher.wait()
        status = refresher.status
        # Mostly silent means the source or the internet is down: try again next time.
        if status.failed * 2 > status.total:
            return state
        return replace(state, prices_on=now.date().isoformat())

    def _sealed(self, state: DailyState, now: datetime) -> DailyState:
        """Sealed products and their prices; the source is made once a day, so ask once a day."""
        return replace(state, sealed_on=now.date().isoformat()) if self._update_sealed() else state

    def _backup(self, state: DailyState, now: datetime) -> DailyState:
        checked = replace(state, backup_checked_on=now.date().isoformat())
        backups = list_backups(self.settings)
        holds = self._fingerprint()
        if backups and holds == state.backed_up:
            age = now.date() - date.fromisoformat(backups[0].created_at.date().isoformat())
            if age.days < _AT_LEAST_EVERY_DAYS:
                return checked
        if backups_full(self.settings):
            log.warning("automatic backup skipped: the backup space is full")
            return checked
        create_backup(self.settings, now)
        return replace(checked, backed_up=holds)

    def _fingerprint(self) -> str:
        """Changes when your own records or photos do, and not when only prices do."""
        digest = hashlib.sha256()
        db = sqlite3.connect(self.settings.db_path)
        try:
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            for (table,) in tables.fetchall():
                if table in _NOT_YOURS:
                    continue
                digest.update(table.encode())
                for row in db.execute(f'SELECT * FROM "{table}" ORDER BY rowid'):
                    digest.update(repr(row).encode())
        finally:
            db.close()
        folder = self.settings.scan_image_dir
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            digest.update(f"{path.relative_to(folder).as_posix()}:{path.stat().st_size}".encode())
        return digest.hexdigest()

    def _load(self) -> DailyState:
        try:
            return DailyState(**json.loads(self._path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return DailyState()

    def _save(self, state: DailyState) -> None:
        self._path.write_text(json.dumps(asdict(state)), encoding="utf-8")


def backups_full(settings: Settings) -> bool:
    """No room for one more the size of the last, within the space set aside. Old backups
    are never deleted to make room: that is the owner's to decide."""
    backups = list_backups(settings)
    if not backups:
        return False
    return sum(b.size for b in backups) + backups[0].size > settings.backup_max_gb * 1e9
