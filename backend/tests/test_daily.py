from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from cardplatform.api import create_app, get_backup_settings
from cardplatform.backup import list_backups
from cardplatform.collection.store import CollectionStore
from cardplatform.config import Settings
from cardplatform.daily import DailyJobs
from cardplatform.db.models import Card, CardSet, PriceSnapshot
from cardplatform.db.session import Database
from cardplatform.prices.refresher import RefreshStatus

DAY = datetime(2026, 12, 23, 9, 0)


class Refresher:
    def __init__(self):
        self.runs, self.status = 0, RefreshStatus(total=10, done=10)

    def start(self):
        self.runs += 1

    def wait(self):
        pass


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
        CollectionStore(s).add("base1-4")
    yield db
    db.engine.dispose()


def add_price(database, day):
    with database.session() as s:
        s.add(PriceSnapshot(card_id="base1-4", source="tcgplayer", variant="holofoil", market=1.0,
                            source_updated_at=day))
        s.commit()


def test_prices_once_a_day_even_after_a_restart(settings, database):
    refresher = Refresher()
    for hours in (0, 1, 2):
        DailyJobs(settings, lambda: refresher).run_due(DAY + timedelta(hours=hours))
    assert refresher.runs == 1
    DailyJobs(settings, lambda: refresher).run_due(DAY + timedelta(days=1))
    assert refresher.runs == 2


def test_prices_are_tried_again_when_the_source_was_down(settings, database):
    refresher = Refresher()
    refresher.status = RefreshStatus(total=10, done=10, failed=9)
    jobs = DailyJobs(settings, lambda: refresher)
    jobs.run_due(DAY)
    jobs.run_due(DAY + timedelta(minutes=15))
    assert refresher.runs == 2


def test_a_backup_only_when_your_own_things_changed_or_a_week_passed(settings, database):
    jobs = DailyJobs(settings, Refresher)
    count = lambda: len(list_backups(settings))  # noqa: E731
    jobs.run_due(DAY)
    assert count() == 1
    add_price(database, "2026/12/24")
    jobs.run_due(DAY + timedelta(days=1))
    assert count() == 1
    with database.session() as s:
        CollectionStore(s).add("base1-4", notes="another")
    jobs.run_due(DAY + timedelta(days=2))
    assert count() == 2
    jobs.run_due(DAY + timedelta(days=8))
    assert count() == 2
    jobs.run_due(DAY + timedelta(days=9))
    assert count() == 3


def test_a_full_backup_space_stops_and_says_so_without_deleting(settings, database):
    app = create_app()
    app.dependency_overrides[get_backup_settings] = lambda: settings
    client = TestClient(app)
    DailyJobs(settings, Refresher).run_due(DAY)
    assert client.get("/backup-schedule").json() == {
        "automatic": False, "full": False, "limit_gb": 3.0,
    }  # fmt: skip
    settings.backup_max_gb = 1e-9
    DailyJobs(settings, Refresher).run_due(DAY + timedelta(days=30))
    assert len(list_backups(settings)) == 1
    assert client.get("/backup-schedule").json()["full"] is True


def test_one_failing_job_does_not_stop_the_other(settings, database):
    def broken():
        raise RuntimeError("no internet")

    DailyJobs(settings, broken).run_due(DAY)
    assert len(list_backups(settings)) == 1
