"""One-file backups of what cannot be downloaded again: the database (cards owned,
prices paid, price history, scan labels) and the original scan photos.

Card art, the recognition index and straightened scans are left out: the app can rebuild
those, and they are several gigabytes. Backups sit on the same disk as the data, so they
cover mistakes, not a dead drive; that is why the app offers each one as a download.
Nothing here ever deletes a backup, and restoring one makes a backup first.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath

from cardplatform.config import Settings
from cardplatform.db.session import Database

_NAME = re.compile(r"cards-\d{8}-\d{6}\.zip")
_lock = threading.Lock()


@dataclass(frozen=True)
class Backup:
    name: str
    created_at: datetime
    size: int


@dataclass(frozen=True)
class Contents:
    """What a backup, or the app right now, holds."""

    entries: int
    cards: int
    photos: int


@dataclass(frozen=True)
class Restored:
    now: Contents
    # The state just before, so that a restore can be undone like any other.
    before: Backup
    photos_added: int


class BadBackup(ValueError):
    """The file is damaged or is not one of ours. Nothing was changed."""


def backup_dir(settings: Settings) -> Path:
    return settings.data_dir / "backups"


def list_backups(settings: Settings) -> list[Backup]:
    """Finished backups, newest first."""
    folder = backup_dir(settings)
    if not folder.is_dir():
        return []
    found = [p for p in folder.iterdir() if _NAME.fullmatch(p.name)]
    return [_describe(p) for p in sorted(found, key=lambda p: p.name, reverse=True)]


def backup_path(settings: Settings, name: str) -> Path | None:
    """The file for a backup name, or None. The name must match exactly, so a request
    can never reach outside the backup folder."""
    if not _NAME.fullmatch(name):
        return None
    path = backup_dir(settings) / name
    return path if path.is_file() else None


def create_backup(
    settings: Settings, now: datetime | None = None, *, always: bool = False
) -> Backup:
    """Copy, check, then publish under its final name, so a listed backup is a whole one.
    `always` makes one even when the last is less than a minute old."""
    with _lock:
        folder = backup_dir(settings)
        folder.mkdir(parents=True, exist_ok=True)
        photos = sorted(p for p in settings.scan_image_dir.rglob("*") if p.is_file())
        needed = settings.db_path.stat().st_size * 2 + sum(p.stat().st_size for p in photos)
        if shutil.disk_usage(folder).free < needed * 1.2:
            raise OSError("There is not enough free space for a backup.")

        stamp = now or datetime.now()
        while (final := folder / f"cards-{stamp:%Y%m%d-%H%M%S}.zip").exists():
            stamp += timedelta(seconds=1)  # never replace a backup
        # Tapping twice, or anything calling this in a loop, must not fill the disk.
        latest = next(iter(list_backups(settings)), None)
        made = (now or datetime.now()).astimezone()
        if not always and latest is not None and abs((made - latest.created_at).total_seconds()) < 60:
            return latest
        with tempfile.TemporaryDirectory(dir=folder, prefix="making-") as tmp:
            database = Path(tmp) / "cardplatform.sqlite3"
            _copy_database(settings.db_path, database)
            part = Path(tmp) / "backup.zip"
            with zipfile.ZipFile(part, "w") as archive:
                archive.write(database, database.name, compress_type=zipfile.ZIP_DEFLATED)
                for photo in photos:
                    # Photos are already compressed; storing them is faster and as small.
                    archive.write(photo, f"scans/{photo.relative_to(settings.scan_image_dir).as_posix()}")
            with zipfile.ZipFile(part) as archive:
                if archive.testzip() is not None:
                    raise OSError("The backup did not read back correctly.")
            part.replace(final)
        return _describe(final)


def current_contents(settings: Settings) -> Contents:
    photos = sum(1 for p in settings.scan_image_dir.rglob("*") if p.is_file())
    return _count(settings.db_path, photos)


def backup_contents(settings: Settings, path: Path) -> Contents:
    """Read a backup all the way through, so this also proves that it can be restored."""
    with tempfile.TemporaryDirectory(dir=backup_dir(settings), prefix="reading-") as tmp:
        database, photos = _open_backup(path, Path(tmp))
        return _count(database, len(photos))


def restore_backup(settings: Settings, path: Path) -> Restored:
    """Put the database back as it was, and any scan photos that are missing.

    Kept from now: card sets and prices the backup is too old to know, the devices signed
    up for notifications, and every photo. The database is replaced in one step with
    SQLite's own copy, so the app can stay open and a failure leaves it as it was.
    """
    folder = backup_dir(settings)
    with tempfile.TemporaryDirectory(dir=folder, prefix="restoring-") as tmp:
        database, photos = _open_backup(path, Path(tmp))
        before = create_backup(settings, always=True)
        with _lock:
            _add_what_is_newer(database, settings.db_path)
            added = _restore_photos(path, photos, settings.scan_image_dir)
            src = sqlite3.connect(database)
            dst = sqlite3.connect(settings.db_path, timeout=30)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
    return Restored(now=current_contents(settings), before=before, photos_added=added)


def _open_backup(path: Path, tmp: Path) -> tuple[Path, list[str]]:
    """Unpack and check the database, and list the photos. BadBackup when unsound."""
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise BadBackup("This backup is damaged.")
            photos = [n for n in archive.namelist() if n != "cardplatform.sqlite3"]
            for name in photos:
                parts = PurePosixPath(name).parts
                if parts[0] != "scans" or ".." in parts or "\\" in name or ":" in name:
                    raise BadBackup("This file is not a backup of this app.")
            archive.extract("cardplatform.sqlite3", tmp)
        database = tmp / "cardplatform.sqlite3"
        db = sqlite3.connect(database)
        try:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise BadBackup("This backup is damaged.")
            db.execute("SELECT 1 FROM collection_items, cards LIMIT 1")
        finally:
            db.close()
    except (zipfile.BadZipFile, zlib.error, KeyError, sqlite3.DatabaseError) as exc:
        raise BadBackup("This backup is damaged, or is not one of this app's.") from exc
    # A backup from an older version gets the columns added since.
    current = Database(Settings(data_dir=tmp))
    current.create_all()
    current.engine.dispose()
    return database, photos


def _add_what_is_newer(database: Path, live: Path) -> None:
    db = sqlite3.connect(database)
    try:
        db.execute("ATTACH DATABASE ? AS live", (str(live),))
        for table in ("card_sets", "cards", "price_snapshots", "sealed_products", "push_subscriptions"):
            columns = ", ".join(r[1] for r in db.execute(f"PRAGMA main.table_info({table})"))
            db.execute(
                f"INSERT OR IGNORE INTO main.{table} ({columns}) SELECT {columns} FROM live.{table}"
            )
        db.commit()
    finally:
        db.close()


def _restore_photos(path: Path, photos: list[str], folder: Path) -> int:
    added = 0
    with zipfile.ZipFile(path) as archive:
        for name in photos:
            target = folder.joinpath(*PurePosixPath(name).parts[1:])
            if target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(name))
            added += 1
    return added


def _count(database: Path, photos: int) -> Contents:
    db = sqlite3.connect(database)
    try:
        entries, cards = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(quantity), 0) FROM collection_items"
        ).fetchone()
    finally:
        db.close()
    return Contents(entries=entries, cards=cards, photos=photos)


def _copy_database(source: Path, target: Path) -> None:
    """SQLite's own online copy: safe while the app is writing, unlike copying the file."""
    src = sqlite3.connect(source)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        # Keys for sending notifications to your devices do not belong in a file that gets
        # copied around; VACUUM removes them from the file, not just from the table.
        dst.execute("DELETE FROM push_subscriptions")
        dst.commit()
        dst.execute("VACUUM")
        if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise OSError("The copied database did not pass its check.")
    finally:
        dst.close()
        src.close()


def _describe(path: Path) -> Backup:
    created = datetime.strptime(path.stem, "cards-%Y%m%d-%H%M%S").astimezone()
    return Backup(name=path.name, created_at=created, size=path.stat().st_size)
