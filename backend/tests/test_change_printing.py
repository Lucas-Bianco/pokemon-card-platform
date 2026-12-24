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
    assert response.status_code == 200
    assert rows(store) == [("reverseHolofoil", 1, 1.0), ("reverseHolofoil", 1, 9.0)]


def test_patch_changes_only_what_was_sent(client, store):
    item = store.add("sv9-19", quantity=2, acquired_price=1.5, notes="gift")
    url = f"/collection/{item.id}"
    assert client.patch(url, json={"condition": "LP"}).json()["acquired_price"] == 1.5
    assert client.patch(url, json={"acquired_price": None}).json()["condition"] == "LP"
    for bad in ({"own_value": 0}, {"own_value": -1}, {"acquired_price": -1}, {"copies": 0}):
        assert client.patch(url, json=bad).status_code == 422
    assert client.patch(url, json={"own_value": 5, "copies": 3}).status_code == 409
    assert rows(store) == [("normal", 2, None)]


def test_delete_touches_only_the_named_row(client, store):
    store.add("sv9-19", quantity=2, acquired_price=1.0)
    second = store.add("sv9-19", quantity=2, acquired_price=2.0)
    assert client.delete(f"/collection/{second.id}?quantity=1").status_code == 204
    assert rows(store) == [("normal", 2, 1.0), ("normal", 1, 2.0)]
    assert client.delete(f"/collection/{second.id}").status_code == 204
    assert client.delete(f"/collection/{second.id}").status_code == 404
    assert rows(store) == [("normal", 2, 1.0)]


def test_putting_a_removed_card_back_restores_all_of_it(client, store):
    body = {
        "card_id": "sv9-19", "variant": "holofoil", "quantity": 2, "acquired_price": 3.0,
        "condition": "PSA 9", "notes": "gift", "acquired_at": "2025-01-02T00:00:00Z", "own_value": 40.0,
    }
    client.post("/collection", json=body)
    row = client.get("/collection/portfolio").json()["items"][0]
    assert row["acquired_at"].startswith("2025-01-02")
    assert {k: row[k] for k in body if k != "acquired_at"} == {
        k: v for k, v in body.items() if k != "acquired_at"
    }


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


def price(store, *variants):
    for v in variants:
        store.session.add(
            PriceSnapshot(
                card_id="sv9-19", source="tcgplayer", variant=v, market=1.0,
                source_updated_at="2026/10/15",
            )
        )
    store.session.commit()


def unsure(client):
    return [
        (i["variant"], i["quantity"])
        for i in client.get("/collection/portfolio").json()["items"]
        if i["printing_unsure"]
    ]


def test_only_cards_with_a_choice_are_asked_about(client, store):
    store.add("sv9-19")
    assert unsure(client) == []  # nothing on file to choose from
    price(store, "normal")
    assert unsure(client) == []
    price(store, "reverseHolofoil")
    assert unsure(client) == [("normal", 1)]


def test_saying_it_is_the_regular_one_is_remembered_until_more_are_added(client, store):
    price(store, "normal", "reverseHolofoil")
    item = store.add("sv9-19", quantity=2)
    client.post(f"/collection/{item.id}/printing", json={"variant": "normal"})
    assert unsure(client) == []
    store.add("sv9-19")
    assert unsure(client) == [("normal", 3)]


def test_changing_some_copies_still_asks_about_the_rest(client, store):
    price(store, "normal", "reverseHolofoil")
    item = store.add("sv9-19", quantity=3)
    url = f"/collection/{item.id}/printing"
    client.post(url, json={"variant": "reverseHolofoil", "quantity": 1})
    assert unsure(client) == [("normal", 2)]
    client.post(url, json={"variant": "normal", "quantity": 2})
    assert unsure(client) == []


def test_answering_right_after_adding_leaves_settled_copies_settled(client, store):
    price(store, "normal", "reverseHolofoil")
    first = client.post("/collection", json={"card_id": "sv9-19", "quantity": 4}).json()
    assert first["rest_checked"] is True  # there was nothing before it
    client.post(f"/collection/{first['id']}/printing", json={"variant": "normal"})
    for answer in ("normal", "reverseHolofoil"):
        added = client.post("/collection", json={"card_id": "sv9-19"}).json()
        assert added["rest_checked"] is True
        client.post(
            f"/collection/{added['id']}/printing",
            json={"variant": answer, "quantity": 1, "rest_checked": added["rest_checked"]},
        )
        assert unsure(client) == []
    assert rows(store) == [("normal", 5, None), ("reverseHolofoil", 1, None)]


def test_answering_for_a_new_copy_does_not_settle_older_unknown_ones(client, store):
    price(store, "normal", "reverseHolofoil")
    store.add("sv9-19", quantity=4)
    added = client.post("/collection", json={"card_id": "sv9-19"}).json()
    assert added["rest_checked"] is False
    client.post(
        f"/collection/{added['id']}/printing",
        json={"variant": "normal", "quantity": 1, "rest_checked": False},
    )
    assert unsure(client) == [("normal", 5)]
