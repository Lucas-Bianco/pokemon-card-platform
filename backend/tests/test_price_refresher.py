import threading

import pytest
from fastapi.testclient import TestClient

from cardplatform.api import create_app, get_price_refresher
from cardplatform.config import Settings
from cardplatform.db.models import Card, CardSet, CollectionItem, PriceSnapshot
from cardplatform.db.session import Database
from cardplatform.prices.provider import PriceQuote
from cardplatform.prices.refresher import PriceRefresher


class StubProvider:
    """base1-4 has a price, base1-58 has none, base1-2 gets no answer, base1-1 blows up."""

    def __init__(self):
        self.calls = []
        self.gave_up = False
        self.go = threading.Event()
        self.go.set()

    def fetch(self, card_id):
        self.go.wait(5)
        self.calls.append(card_id)
        self.gave_up = card_id == "base1-2"
        if card_id == "base1-1":
            raise RuntimeError("boom")
        if card_id == "base1-4":
            return [PriceQuote(card_id, "tcgplayer", "holofoil", market=954.65, source_updated_at="2026/10/15")]
        return []


@pytest.fixture
def database(tmp_path):
    db = Database(Settings(data_dir=tmp_path))
    db.create_all()
    with db.session() as s:
        s.add(CardSet(id="base1", name="Base", series="Base"))
        for n in ("1", "2", "4", "58", "99"):
            s.add(Card(id=f"base1-{n}", set_id="base1", name=n, number=n))
        s.commit()
        for card_id, variant in (("base1-1", "normal"), ("base1-2", "normal"), ("base1-4", "normal"),
                                 ("base1-4", "reverseHolofoil"), ("base1-58", "normal")):
            s.add(CollectionItem(card_id=card_id, variant=variant))
        s.commit()
    return db


def test_checks_each_owned_card_once_and_one_bad_card_does_not_stop_it(database):
    provider = StubProvider()
    refresher = PriceRefresher(database.session, lambda: provider)
    refresher.start()
    refresher.wait(10)

    assert provider.calls == ["base1-1", "base1-2", "base1-4", "base1-58"]
    s = refresher.status
    assert (s.running, s.total, s.done, s.updated, s.failed) == (False, 4, 4, 1, 2)
    with database.session() as session:
        assert session.query(PriceSnapshot).one().market == 954.65


def test_a_second_tap_joins_the_update_already_running(database):
    provider = StubProvider()
    provider.go.clear()
    app = create_app()
    refresher = PriceRefresher(database.session, lambda: provider)
    app.dependency_overrides[get_price_refresher] = lambda: refresher
    client = TestClient(app)

    assert client.get("/collection/prices/refresh").json()["running"] is False
    first = client.post("/collection/prices/refresh")
    assert first.status_code == 202
    client.post("/collection/prices/refresh")
    assert client.get("/collection/prices/refresh").json()["running"] is True
    provider.go.set()
    refresher.wait(10)

    assert len(provider.calls) == 4
    assert client.get("/collection/prices/refresh").json()["done"] == 4


def test_a_source_that_cannot_start_reports_not_running(database):
    def broken():
        raise RuntimeError("no provider")

    refresher = PriceRefresher(database.session, broken)
    refresher.start()
    refresher.wait(10)
    assert refresher.status.running is False
