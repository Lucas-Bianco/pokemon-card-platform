"""One-file backups of what cannot be downloaded again: the database (cards owned,
prices paid, price history, scan labels) and the original scan photos.

Card art, the recognition index and straightened scans are left out: the app can rebuild
those, and they are several gigabytes. Backups sit on the same disk as the data, so they
cover mistakes, not a dead drive; that is why the app offers each one as a download.
Nothing here ever deletes a backup.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cardplatform.config import Settings

_NAME = re.compile(r"cards-\d{8}-\d{6}\.zip")
_lock = threading.Lock()


@dataclass(frozen=True)
class Backup:
    name: str
    created_at: datetime
    size: int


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


def create_backup(settings: Settings, now: datetime | None = None) -> Backup:
    """Copy, check, then publish under its final name, so a listed backup is a whole one."""
    with _lock:
        folder = backup_dir(settings)
        folder.mkdir(parents=True, exist_ok=True)
        photos = sorted(p for p in settings.scan_image_dir.rglob("*") if p.is_file())
        needed = settings.db_path.stat().st_size * 2 + sum(p.stat().st_size for p in photos)
        if shutil.disk_usage(folder).free < needed * 1.2:
            raise OSError("There is not enough free space for a backup.")

        final = folder / f"cards-{(now or datetime.now()):%Y%m%d-%H%M%S}.zip"
        # Tapping twice, or anything calling this in a loop, must not fill the disk.
        latest = next(iter(list_backups(settings)), None)
        made = (now or datetime.now()).astimezone()
        if latest is not None and abs((made - latest.created_at).total_seconds()) < 60:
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
