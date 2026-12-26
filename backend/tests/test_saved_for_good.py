"""What the app says it saved is still there on the next request.

Every request gets its own database session here, as in the real app. A test that shares one
session sees rows that were never committed: that hid sales and wants being lost."""

import pytest
from fastapi.testclient import TestClient

from cardplatform.api import create_app, get_session
from cardplatform.db.models import Card, CardSet


@pytest.fixture
def client(database):
    with database.session() as s:
        s.add(CardSet(id="base1", name="Base", series="Base"))
        s.add(Card(id="base1-4", set_id="base1", name="Charizard", number="4"))
        s.commit()

    def own_session():
        with database.session() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_session] = own_session
    return TestClient(app)


def test_a_sale(client):
    saved = client.post("/sold-lots", json={"card_id": "base1-4", "sale_price": 120})
    assert saved.status_code == 201
    assert [i["sale_price"] for i in client.get("/sold-lots").json()["items"]] == [120]
    assert client.get("/sold-lots/summary").json()["total_proceeds"] == 120
    client.delete(f"/sold-lots/{saved.json()['id']}")
    assert client.get("/sold-lots").json()["items"] == []


def test_selling_a_card_you_have_takes_it_out(client):
    row = client.post("/collection", json={"card_id": "base1-4", "quantity": 3}).json()
    sale = {"card_id": "base1-4", "sale_price": 120, "item_id": row["id"]}
    assert client.post("/sold-lots", json={**sale, "quantity": 2}).status_code == 201
    assert [i["quantity"] for i in client.get("/collection").json()] == [1]
    # More than there are, or another printing: neither a sale nor a card gone.
    for wrong in ({"quantity": 2}, {"variant": "holofoil"}, {"item_id": 99}):
        assert client.post("/sold-lots", json={**sale, **wrong}).status_code == 400
    assert [i["quantity"] for i in client.get("/collection").json()] == [1]
    assert len(client.get("/sold-lots").json()["items"]) == 1
    assert client.post("/sold-lots", json=sale).status_code == 201
    assert client.get("/collection").json() == []
    assert len(client.get("/sold-lots").json()["items"]) == 2


def test_a_wanted_card_and_its_changes(client):
    want = "/wants/items/base1-4/normal"
    assert client.post("/wants/items", json={"card_id": "base1-4"}).status_code == 201
    assert client.patch(want, json={"target_price": 90, "note": "clean"}).status_code == 200
    (kept,) = client.get("/wants").json()["items"]
    assert (kept["target_price"], kept["note"]) == (90, "clean")
    client.delete(want)
    assert client.get("/wants").json()["items"] == []


def test_a_card_its_details_and_its_place(client):
    added = client.post("/collection", json={"card_id": "base1-4"})
    assert added.status_code == 201
    (row,) = client.get("/collection").json()
    changed = client.patch(f"/collection/{row['id']}", json={"condition": "NM", "own_value": 50})
    assert changed.status_code == 200
    placed = client.post("/collection/locate", json={"location": "Box", "card_ids": ["base1-4"]})
    assert placed.status_code == 200
    (row,) = client.get("/collection").json()
    assert (row["condition"], row["own_value"], row["location"]) == ("NM", 50, "Box")
    client.delete(f"/collection/{row['id']}")
    assert client.get("/collection").json() == []


def test_a_binder_card_an_alert_and_a_sealed_purchase(client):
    assert client.post("/binder/items", json={"card_id": "base1-4"}).status_code == 201
    assert len(client.get("/binder").json()["items"]) == 1
    alert = {"card_id": "base1-4", "alert_type": "price_target", "target_price": 100}
    assert client.post("/watchlist", json=alert).status_code == 201
    assert len(client.get("/watchlist").json()) == 1
    assert client.post("/sealed/ledger", json={"query": "Tin", "cost_per_unit": 20}).status_code == 201
    assert len(client.get("/sealed/ledger").json()["purchases"]) == 1
