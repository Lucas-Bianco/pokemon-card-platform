import pytest
from fastapi.testclient import TestClient

from cardplatform.api import create_app, get_session
from cardplatform.collection.store import CollectionStore
from cardplatform.db.models import Card, CardSet, PriceSnapshot


@pytest.fixture
def store(db):
    db.add(CardSet(id="sv9", name="Journey Together", series="SV"))
    db.add(Card(id="sv9-19", set_id="sv9", name="Nymble", number="19"))
    db.commit()
    return CollectionStore(db)


@pytest.fixture
def client(store):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: store.session
    return TestClient(app)


def rows(store):
    return [(i.variant, i.quantity, i.acquired_price) for i in store.list_items()]


def test_changing_every_copy_keeps_the_same_row(store):
    item = store.add("sv9-19", quantity=2, acquired_price=1.5)
    item_id = item.id
    assert store.change_printing(item_id, "reverseHolofoil").id == item_id
    assert rows(store) == [("reverseHolofoil", 2, 1.5)]


def test_changing_one_copy_splits_the_row_and_keeps_what_was_paid(store):
    item = store.add("sv9-19", quantity=2, acquired_price=1.5, condition="NM", notes="gift")
    new = store.change_printing(item.id, "reverseHolofoil", quantity=1)
    assert rows(store) == [("normal", 1, 1.5), ("reverseHolofoil", 1, 1.5)]
    assert (new.condition, new.notes, new.acquired_at) == ("NM", "gift", item.acquired_at)


def test_copies_join_a_matching_row(store):
    item = store.add("sv9-19", quantity=2, notes="a")
    store.add("sv9-19", variant="reverseHolofoil", quantity=3, notes="b")
    target = store.change_printing(item.id, "reverseHolofoil")
    assert rows(store) == [("reverseHolofoil", 5, None)]
    assert target.notes == "b; a"


def test_rows_with_different_prices_paid_are_never_merged(client, store):
    item = store.add("sv9-19", acquired_price=1.0)
    store.add("sv9-19", variant="reverseHolofoil", acquired_price=9.0)
    response = client.post(f"/collection/{item.id}/printing", json={"variant": "reverseHolofoil"})
    assert response.status_code == 409
    assert "different price paid" in response.json()["detail"]
    assert rows(store) == [("normal", 1, 1.0), ("reverseHolofoil", 1, 9.0)]


def test_bad_requests_change_nothing(client, store):
    item = store.add("sv9-19", quantity=2)
    url = f"/collection/{item.id}/printing"
    assert client.post(url, json={"variant": "holofoil", "quantity": 3}).status_code == 409
    assert client.post(url, json={"variant": "holofoil", "quantity": 0}).status_code == 422
    assert client.post(url, json={"variant": "shiny"}).status_code == 422
    assert client.post("/collection/999/printing", json={"variant": "holofoil"}).status_code == 404
    assert rows(store) == [("normal", 2, None)]


def test_portfolio_says_which_printing_normal_means(client, store):
    store.session.add(PriceSnapshot(card_id="sv9-19", source="tcgplayer", variant="holofoil", market=2.0))
    store.session.commit()
    store.add("sv9-19")
    item = client.get("/collection/portfolio").json()["items"][0]
    assert (item["variant"], item["printing"], item["market_price"]) == ("normal", "holofoil", 2.0)
