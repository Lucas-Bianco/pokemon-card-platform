import csv
import io

import numpy as np
import pytest
from fastapi.testclient import TestClient

from cardplatform.api import _import_row_from_dict, create_app, get_session
from cardplatform.collection.store import CollectionStore, Placed
from cardplatform.db.models import Card, CardSet
from cardplatform.recognition.detectors import reading_order

PAGE = "Red binder, page 4"


@pytest.fixture
def store(db):
    db.add(CardSet(id="sv9", name="Journey Together", series="SV"))
    db.add(Card(id="sv9-19", set_id="sv9", name="Nymble", number="19"))
    db.add(Card(id="sv9-35", set_id="sv9", name="Lotad", number="35"))
    db.commit()
    return CollectionStore(db)


@pytest.fixture
def client(store):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: store.session
    return TestClient(app)


def rows(store):
    return sorted((i.card_id, i.variant, i.quantity, i.location or "") for i in store.list_items())


def test_saving_a_page_never_adds_a_copy(store):
    store.add("sv9-19")
    placed = store.locate(["sv9-19", "sv9-35"], PAGE)
    assert [p.status for p in placed] == ["saved", "not_owned"]
    assert rows(store) == [("sv9-19", "normal", 1, PAGE)]


def test_saving_the_same_page_again_changes_nothing(store):
    store.add("sv9-19", quantity=3)
    for _ in range(2):
        store.locate(["sv9-19"], PAGE)
        assert rows(store) == [("sv9-19", "normal", 1, PAGE), ("sv9-19", "normal", 2, "")]


def test_a_card_seen_twice_is_two_copies(store):
    store.add("sv9-19", quantity=2)
    store.locate(["sv9-19"], PAGE)
    placed = store.locate(["sv9-19", "sv9-19", "sv9-19"], PAGE)
    assert [p.status for p in placed] == ["saved", "saved", "not_owned"]
    assert rows(store) == [("sv9-19", "normal", 2, PAGE)]


def test_copies_with_no_place_are_used_before_one_is_moved(store):
    store.add("sv9-19", location="Box")
    store.add("sv9-19")
    assert store.locate(["sv9-19"], PAGE) == [Placed("sv9-19", "saved")]
    assert rows(store) == [("sv9-19", "normal", 1, "Box"), ("sv9-19", "normal", 1, PAGE)]


def test_a_card_that_moved_says_from_where(store):
    store.add("sv9-19", location="Box")
    assert store.locate(["sv9-19"], PAGE) == [Placed("sv9-19", "saved", "Box")]


def test_it_does_not_guess_which_of_two_different_copies_it_is(store):
    store.add("sv9-19")
    store.add("sv9-19", variant="reverseHolofoil")
    before = rows(store)
    assert store.locate(["sv9-19"], PAGE) == [Placed("sv9-19", "unsure")]
    assert rows(store) == before
    # Both on the page leaves nothing to guess.
    assert {p.status for p in store.locate(["sv9-19", "sv9-19"], PAGE)} == {"saved"}


def test_what_was_paid_stays_with_each_copy(store):
    store.add("sv9-19", acquired_price=1.0)
    store.add("sv9-19", acquired_price=5.0)
    store.locate(["sv9-19", "sv9-19"], PAGE)
    assert sorted(i.acquired_price for i in store.list_items()) == [1.0, 5.0]


def test_a_new_copy_does_not_take_on_the_first_ones_place(store):
    store.add("sv9-19", location=PAGE)
    store.add("sv9-19")
    assert rows(store) == [("sv9-19", "normal", 1, ""), ("sv9-19", "normal", 1, PAGE)]


def test_changing_the_printing_keeps_the_place(store):
    item = store.add("sv9-19", quantity=2, location=PAGE)
    store.change_printing(item.id, "reverseHolofoil", quantity=1)
    assert {i.location for i in store.list_items()} == {PAGE}


def test_the_api_sets_shows_and_clears_a_place(client):
    made = client.post("/collection", json={"card_id": "sv9-19", "location": "  Red binder,  page 4 "})
    assert made.json()["location"] == PAGE
    url = f"/collection/{made.json()['id']}"
    assert client.get("/collection/portfolio").json()["items"][0]["location"] == PAGE
    assert client.patch(url, json={"notes": "x"}).json()["location"] == PAGE
    assert client.patch(url, json={"location": " "}).json()["location"] is None
    answer = client.post("/collection/locate", json={"card_ids": ["sv9-19"], "location": PAGE})
    assert answer.json() == [{"card_id": "sv9-19", "status": "saved", "moved_from": None}]


@pytest.mark.parametrize("body", [{"card_ids": [], "location": PAGE}, {"card_ids": ["a"], "location": " "}])
def test_a_page_needs_cards_and_a_place(client, body):
    assert client.post("/collection/locate", json=body).status_code == 422


def test_a_place_survives_export_and_import(client):
    client.post("/collection", json={"card_id": "sv9-19", "location": PAGE})
    text = client.get("/collection/export", params={"format": "csv"}).text
    row = next(r for r in csv.DictReader(io.StringIO(text)) if r.get("card_id") == "sv9-19")
    assert _import_row_from_dict(1, row).location == PAGE


@pytest.mark.parametrize("text", ["=1+1", "+1", "-1", "@x", "'=1", "'plain", "plain"])
def test_exported_text_is_never_a_formula_and_comes_back_the_same(client, text):
    client.post("/collection", json={"card_id": "sv9-19", "location": text, "notes": text, "condition": text})
    out = client.get("/collection/export", params={"format": "csv"}).text
    row = next(r for r in csv.DictReader(io.StringIO(out)) if r.get("card_id") == "sv9-19")
    assert row["location"][0] not in "=+-@"
    back = _import_row_from_dict(1, row)
    assert (back.location, back.notes, back.condition) == (text, text, text)


def test_a_space_or_semicolon_does_not_hide_a_formula(client):
    client.post("/collection", json={"card_id": "sv9-19", "notes": " \t=1+1", "condition": "a;=1+1"})
    out = client.get("/collection/export", params={"format": "csv"}).text
    assert "\"' \t=1+1\"" in out
    assert '"a;=1+1"' in out  # one cell when commas separate cells, as in the file itself


def _card(x, y):
    return np.array([[x, y], [x + 60, y], [x + 60, y + 84], [x, y + 84]], dtype="float32")


def test_reading_order_follows_a_tilted_page_with_an_empty_pocket():
    # Each row slopes down 20px across the page; the middle pocket is empty.
    grid = [(c, r) for r in range(3) for c in range(3) if (c, r) != (1, 1)]
    quads = [_card(c * 80 - r * 10, r * 100 + c * 10) for c, r in grid]
    shuffled = [5, 0, 7, 3, 1, 6, 2, 4]
    order = reading_order([quads[i] for i in shuffled])
    assert [shuffled[i] for i in order] == list(range(8))
    assert reading_order([]) == []
