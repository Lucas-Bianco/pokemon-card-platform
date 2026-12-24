import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from cardplatform import backup
from cardplatform.api import create_app, get_backup_settings
from cardplatform.collection.store import CollectionStore
from cardplatform.config import Settings
from cardplatform.db.models import Card, CardSet, PriceSnapshot, PushSubscription
from cardplatform.db.session import Database


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def database(settings):
    db = Database(settings)
    db.create_all()
    with db.session() as s:
        s.add(CardSet(id="base1", name="Base", series="Base"))
        s.add(Card(id="base1-4", set_id="base1", name="Charizard", number="4"))
        s.commit()
        CollectionStore(s).add("base1-4", quantity=2, acquired_price=20, notes="gift")
    settings.scan_image_dir.mkdir()
    (settings.scan_image_dir / "one.png").write_bytes(b"one")
    yield db
    db.engine.dispose()


@pytest.fixture
def client(settings, database):
    app = create_app()
    app.dependency_overrides[get_backup_settings] = lambda: settings
    return TestClient(app)


def holdings(database):
    with database.session() as s:
        return [(i.card_id, i.quantity, i.acquired_price, i.notes) for i in CollectionStore(s).list_items()]


ORIGINAL = [("base1-4", 2, 20.0, "gift")]


def test_restoring_while_the_app_is_open_and_undoing_it(client, settings, database):
    name = client.post("/backups").json()["name"]
    with database.session() as reader:
        item = CollectionStore(reader).list_items()[0]
        CollectionStore(reader).remove_item(item.id)
        reader.execute(select(Card)).all()  # a read that is still open
        seen = client.get(f"/backups/{name}/contents").json()
        assert seen == {
            "backup": {"entries": 1, "cards": 2, "photos": 1},
            "now": {"entries": 0, "cards": 0, "photos": 1},
        }
        done = client.post(f"/backups/{name}/restore")
    assert done.status_code == 200
    assert done.json()["now"] == seen["backup"]
    assert holdings(database) == ORIGINAL
    # The app can still write, and the state before is itself a backup.
    with database.session() as s:
        CollectionStore(s).add("base1-4", acquired_price=5)
    before = done.json()["before"]["name"]
    assert before != name
    assert client.post(f"/backups/{before}/restore").json()["now"]["entries"] == 0
    assert holdings(database) == []
    assert len(client.get("/backups").json()) == 3


def test_newer_sets_prices_devices_and_photos_are_kept(client, settings, database):
    name = client.post("/backups").json()["name"]
    with database.session() as s:
        s.add(CardSet(id="me6", name="New", series="Mega"))
        s.add(Card(id="me6-1", set_id="me6", name="Newcomer", number="1"))
        s.add(PriceSnapshot(card_id="base1-4", source="tcgplayer", variant="normal", market=9.0,
                            source_updated_at="2026/12/23"))
        s.add(PushSubscription(endpoint="https://push", p256dh="k", auth="a"))
        s.commit()
    (settings.scan_image_dir / "one.png").write_bytes(b"changed")
    (settings.scan_image_dir / "two.png").write_bytes(b"two")
    assert client.post(f"/backups/{name}/restore").json()["photos_added"] == 0
    with database.session() as s:
        assert s.get(Card, "me6-1").name == "Newcomer"
        assert s.scalars(select(PriceSnapshot.market)).all() == [9.0]
        assert s.scalars(select(PushSubscription.endpoint)).all() == ["https://push"]
    assert sorted(p.read_bytes() for p in settings.scan_image_dir.iterdir()) == [b"changed", b"two"]


def test_a_new_computer_gets_everything_back(client, settings, database, tmp_path):
    name = client.post("/backups").json()["name"]
    other = Settings(data_dir=tmp_path / "new")
    fresh = Database(other)
    fresh.create_all()
    folder = backup.backup_dir(other)
    folder.mkdir()
    (folder / name).write_bytes((backup.backup_dir(settings) / name).read_bytes())
    done = backup.restore_backup(other, folder / name)
    assert (done.now.cards, done.photos_added) == (2, 1)
    assert holdings(fresh) == ORIGINAL
    assert (other.scan_image_dir / "one.png").read_bytes() == b"one"
    fresh.engine.dispose()


def test_a_backup_from_before_a_column_existed(client, settings, database):
    name = client.post("/backups").json()["name"]
    path = backup.backup_dir(settings) / name
    old = settings.data_dir / "old.sqlite3"
    with zipfile.ZipFile(path) as z:
        old.write_bytes(z.read("cardplatform.sqlite3"))
    db = sqlite3.connect(old)
    db.execute("ALTER TABLE collection_items DROP COLUMN location")
    db.commit()
    db.close()
    with zipfile.ZipFile(path, "w") as z:
        z.write(old, "cardplatform.sqlite3")
    assert client.post(f"/backups/{name}/restore").status_code == 200
    with database.session() as s:
        assert CollectionStore(s).list_items()[0].location is None


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)


@pytest.mark.parametrize("kind", ["not a zip", "no database", "not a database", "escapes"])
def test_a_bad_file_changes_nothing(client, settings, database, kind):
    folder = backup.backup_dir(settings)
    folder.mkdir()
    path = folder / "cards-20260101-000000.zip"
    good = settings.db_path.read_bytes()
    if kind == "not a zip":
        path.write_bytes(b"hello")
    elif kind == "no database":
        _zip(path, {"scans/x.png": b"x"})
    elif kind == "not a database":
        _zip(path, {"cardplatform.sqlite3": b"not a database at all" * 200})
    else:
        _zip(path, {"cardplatform.sqlite3": good, "scans/../../evil.txt": b"x"})
    for call in (client.get, client.post):
        end = "contents" if call == client.get else "restore"
        assert call(f"/backups/{path.name}/{end}").status_code == 422
    assert holdings(database) == ORIGINAL
    assert [p.name for p in folder.iterdir()] == [path.name]
    assert not (settings.data_dir.parent / "evil.txt").exists()


def test_a_backup_that_does_not_exist(client):
    assert client.post("/backups/cards-20200101-000000.zip/restore").status_code == 404
    assert client.get("/backups/cards-20200101-000000.zip/contents").status_code == 404
