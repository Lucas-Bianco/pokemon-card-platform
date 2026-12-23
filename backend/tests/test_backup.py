import sqlite3
import zipfile
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from cardplatform import backup
from cardplatform.api import create_app, get_backup_settings
from cardplatform.config import Settings
from cardplatform.db.models import CardSet, PushSubscription
from cardplatform.db.session import Database


@pytest.fixture
def settings(tmp_path):
    s = Settings(data_dir=tmp_path / "data")
    db = Database(s)
    db.create_all()
    with db.session() as session:
        session.add(CardSet(id="base1", name="Base", series="Base"))
        session.add(PushSubscription(endpoint="https://push", p256dh="k", auth="SECRETKEY"))
        session.commit()
    s.scan_image_dir.mkdir(parents=True, exist_ok=True)
    (s.scan_image_dir / "one.png").write_bytes(b"photo")
    (s.data_dir / "credentials.json").write_text("secret")
    return s


def _wal(settings):
    wal = settings.db_path.with_name(settings.db_path.name + "-wal")
    return wal.read_bytes() if wal.exists() else b""


@pytest.fixture
def client(settings):
    app = create_app()
    app.dependency_overrides[get_backup_settings] = lambda: settings
    return TestClient(app)


def test_a_backup_holds_the_database_and_photos_and_nothing_secret(client, settings, tmp_path):
    assert client.get("/backups").json() == []
    made = client.post("/backups")
    assert made.status_code == 201
    name = made.json()["name"]
    assert [b["name"] for b in client.get("/backups").json()] == [name]

    download = tmp_path / "copy.zip"
    download.write_bytes(client.get(f"/backups/{name}").content)
    with zipfile.ZipFile(download) as z:
        assert sorted(z.namelist()) == ["cardplatform.sqlite3", "scans/one.png"]
        assert z.read("scans/one.png") == b"photo"
        z.extractall(tmp_path / "restored")
    db = sqlite3.connect(tmp_path / "restored" / "cardplatform.sqlite3")
    assert db.execute("select name from card_sets").fetchall() == [("Base",)]
    assert db.execute("select count(*) from push_subscriptions").fetchone() == (0,)
    db.close()
    assert b"SECRETKEY" not in (tmp_path / "restored" / "cardplatform.sqlite3").read_bytes()
    assert b"SECRETKEY" in settings.db_path.read_bytes() + _wal(settings)
    assert [p.name for p in backup.backup_dir(settings).iterdir()] == [name]


def test_backups_list_newest_first_and_none_is_replaced(settings):
    first = backup.create_backup(settings, datetime(2026, 1, 1, 9))
    second = backup.create_backup(settings, datetime(2026, 1, 2, 9))
    assert backup.list_backups(settings) == [second, first]


@pytest.mark.parametrize("name", ["credentials.json", "..%2Fcredentials.json", "cards-1.zip"])
def test_only_backups_can_be_downloaded(client, name):
    assert client.get(f"/backups/{name}").status_code == 404


def test_a_full_disk_is_reported_and_leaves_nothing_behind(client, settings, monkeypatch):
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda _: type("U", (), {"free": 0}))
    response = client.post("/backups")
    assert response.status_code == 507
    assert "free space" in response.json()["detail"]
    assert client.get("/backups").json() == []


def test_tapping_again_right_away_does_not_make_another(client):
    assert client.post("/backups").json() == client.post("/backups").json()
    assert len(client.get("/backups").json()) == 1


def test_other_websites_cannot_use_the_api(client):
    assert client.post("/backups", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/backups", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/backups", headers={"Host": "127.0.0.1:8000"}).status_code == 200
    assert client.post("/backups", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 201


def test_imported_values_that_are_not_prices_are_left_empty():
    from cardplatform.api import _import_row_from_dict

    for bad in ("nan", "inf", "-5", "0"):
        assert _import_row_from_dict(1, {"card_id": "x", "own_value": bad}).own_value is None
    row = _import_row_from_dict(1, {"card_id": "x", "own_value": "5", "acquired_price": "nan"})
    assert (row.own_value, row.acquired_price) == (5.0, None)
