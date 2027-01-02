"""The card sorter: which bin, once per photo, and what a run leaves behind."""

import asyncio
import io
import queue
import threading
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from cardplatform.api import (
    create_app,
    get_price_provider,
    get_recognition_service,
    get_session,
    get_sorter,
    get_sorter_readers,
)
from cardplatform.config import Settings
from cardplatform.db.models import Card, CardSet, CatalogPrice, PriceSnapshot, SortedCard
from cardplatform.prices.provider import PriceQuote
from cardplatform.recognition.types import Candidate, OcrReading, RecognitionResult
from cardplatform.sorter.rules import CHECK_ME, Bin, Facts, Placed, place
from cardplatform.sorter.service import SorterService

FIRE = Facts(set_id="base1", kind="Pokémon", types=["Fire"], owned=False)


def bins(*conditions):
    return [Bin(name=f"b{i}", **c) for i, c in enumerate(conditions, 1)]


# -- the rules --------------------------------------------------------------


@pytest.mark.parametrize(
    ("price", "expected"),
    [(5, 1), (4.99, 2), (1, 2), (0.99, 3), (0, 3)],
)
def test_value_ranges_meet_without_a_gap_or_an_overlap(price, expected):
    by_value = bins({"min_price": 5}, {"min_price": 1, "max_price": 5}, {"max_price": 1})
    assert place(by_value, FIRE, {"normal": price}) == Placed(expected)


def test_the_first_bin_that_wants_a_card_gets_it():
    assert place(bins({"set_ids": ["base1"]}, {"types": ["Fire"]}), FIRE, {}) == Placed(1)
    assert place(bins({"set_ids": ["xy1"]}, {"types": ["Fire"]}), FIRE, {}) == Placed(2)


def test_no_price_is_checked_unless_the_price_does_not_matter():
    by_value = bins({"min_price": 1}, {})
    assert place(by_value, FIRE, {"normal": None}) == Placed(CHECK_ME, "no_price")
    assert place(by_value, FIRE, {}) == Placed(CHECK_ME, "no_price")
    # Ruled out by its set, or already taken by an earlier bin.
    assert place(bins({"min_price": 1, "set_ids": ["xy1"]}, {}), FIRE, {}) == Placed(2)
    assert place(bins({"kinds": ["Pokémon"]}, {"min_price": 1}), FIRE, {}) == Placed(1)


def test_a_printing_that_would_change_the_bin_is_asked_about():
    by_value = bins({"min_price": 0.25}, {})
    assert place(by_value, FIRE, {"normal": 0.1, "reverseHolofoil": 0.4}) == Placed(
        CHECK_ME, "printing"
    )
    assert place(by_value, FIRE, {"normal": 0.1, "reverseHolofoil": 0.2}) == Placed(2)
    assert place(by_value, FIRE, {"normal": 0.1, "reverseHolofoil": None}) == Placed(
        CHECK_ME, "no_price"
    )


def test_a_card_no_bin_wants_is_checked():
    assert place(bins({"set_ids": ["xy1"]}), FIRE, {}) == Placed(CHECK_ME, "no_bin")


def test_an_unknown_type_is_checked_but_a_trainer_has_none():
    fire = bins({"types": ["Fire"]}, {})
    unknown = Facts("base1", "Pokémon", None, False)
    assert place(fire, unknown, {}) == Placed(CHECK_ME, "no_type")
    assert place(fire, Facts("base1", "Trainer", None, False), {}) == Placed(2)


def test_only_cards_not_owned():
    keep = bins({"not_owned": True}, {})
    assert place(keep, FIRE, {}) == Placed(1)
    assert place(keep, Facts("base1", "Pokémon", ["Fire"], True), {}) == Placed(2)


# -- the whole way through ----------------------------------------------------


class Scanner:
    persist_crops = True

    def __init__(self):
        self.calls = 0
        self.sees("base1-4")

    def sees(self, card_id, status="confident", candidates=("base1-4", "base1-58")):
        self.result = RecognitionResult(
            card_id=card_id,
            confidence=0.9,
            status=status,
            candidates=tuple(Candidate(c, 0.8) for c in candidates),
            ocr=OcrReading(),
            visual_margin=0.1,
        )

    def recognize(self, image):
        self.calls += 1
        return self.result, None

    def recognize_cut_out(self, card):
        self.calls += 1
        self.cut_outs = [*getattr(self, "cut_outs", []), card.size]
        return self.result


class Prices:
    def __init__(self):
        self.now = {}
        self.asked = []

    def fetch(self, card_id):
        self.asked.append(card_id)
        if card_id not in self.now:
            raise OSError("no internet")
        return [
            PriceQuote(
                card_id=card_id, source="tcgplayer", variant=v, low=None, mid=None, high=None,
                market=m, source_updated_at="2026/12/25",
            )
            for v, m in self.now[card_id].items()
        ]  # fmt: skip


@pytest.fixture
def scanner():
    return Scanner()


@pytest.fixture
def prices():
    return Prices()


@pytest.fixture
def client(database, tmp_path, scanner, prices):
    with database.session() as s:
        s.add(CardSet(id="base1", name="Base", series="Base"))
        for number, name in (("4", "Charizard"), ("58", "Pikachu")):
            s.add(
                Card(id=f"base1-{number}", set_id="base1", name=name, number=number,
                     supertype="Pokémon", types=["Fire"])
            )  # fmt: skip
        s.commit()

    # A session per request, as in the real app.
    def own_session():
        with database.session() as s:
            yield s

    from fastapi import Depends

    def own_sorter(session=Depends(get_session)):
        return SorterService(session, Settings(data_dir=tmp_path))

    readers = queue.Queue()
    for name in ("one", "two"):
        readers.put(name)
    app = create_app()
    app.dependency_overrides[get_session] = own_session
    app.dependency_overrides[get_sorter] = own_sorter
    app.dependency_overrides[get_recognition_service] = lambda: scanner
    app.dependency_overrides[get_price_provider] = lambda: prices
    app.dependency_overrides[get_sorter_readers] = lambda: readers
    return TestClient(app)


def start(client, *conditions):
    payload = {"name": "Mine", "bins": [{"name": f"b{i}", **c} for i, c in enumerate(conditions, 1)]}
    setup = client.post("/sorter/setups", json=payload)
    assert setup.status_code == 201, setup.text
    return client.post("/sorter/runs", json={"setup_id": setup.json()["id"]}).json()["id"]


def photo():
    out = io.BytesIO()
    Image.new("RGB", (1200, 1600), (200, 30, 30)).save(out, "JPEG")
    return out.getvalue()


def sort(client, run, photo_id, content=None):
    return client.post(
        f"/sorter/runs/{run}/cards",
        params={"photo_id": photo_id},
        files={"file": ("c.jpg", content or photo(), "image/jpeg")},
    )


def owned(client):
    return {(i["card_id"], i["variant"]): i["quantity"] for i in client.get("/collection").json()}


VALUE = ({"min_price": 1}, {})


def test_a_photo_gets_a_bin_with_the_price_behind_it(client, prices):
    prices.now["base1-4"] = {"holofoil": 300}
    answer = sort(client, start(client, *VALUE), "p1").json()
    assert (answer["bin"], answer["bin_name"], answer["reason"]) == (1, "b1", None)
    assert (answer["card"]["name"], answer["price"]) == ("Charizard", 300)
    assert answer["price_updated_at"] == "2026/12/25"


def test_the_same_photo_twice_is_one_card_with_one_answer(client, scanner, prices):
    prices.now["base1-4"] = {"holofoil": 300}
    run = start(client, *VALUE)
    first = sort(client, run, "p1").json()
    scanner.sees("base1-58")
    assert sort(client, run, "p1").json() == first
    assert scanner.calls == 1
    client.post(f"/sorter/runs/{run}/finish")
    assert sort(client, run, "p1").json() == first
    assert sort(client, run, "p2").status_code == 409
    assert client.get(f"/sorter/runs/{run}").json()["counts"] == [0, 1, 0]


def test_no_internet_and_no_price_is_check_me(client):
    answer = sort(client, start(client, *VALUE), "p1").json()
    assert (answer["bin"], answer["reason"], answer["price"]) == (0, "no_price", None)


def test_an_old_price_is_used_when_no_newer_one_can_be_had(client, database, prices):
    with database.session() as s:
        s.add(
            PriceSnapshot(
                card_id="base1-4", source="tcgplayer", variant="holofoil", market=250,
                source_updated_at="2026/11/01",
                fetched_at=datetime.now(timezone.utc) - timedelta(days=50),
            )  # fmt: skip
        )
        s.commit()
    answer = sort(client, start(client, *VALUE), "p1").json()
    assert prices.asked == ["base1-4"]
    assert (answer["bin"], answer["price_updated_at"]) == (1, "2026/11/01")


def test_a_fresh_price_is_not_fetched_again_and_none_is_when_it_does_not_matter(client, prices):
    prices.now["base1-4"] = {"holofoil": 300}
    run = start(client, *VALUE)
    sort(client, run, "p1")
    sort(client, run, "p2")
    assert prices.asked == ["base1-4"]
    prices.asked.clear()
    assert sort(client, start(client, {"types": ["Fire"]}), "p1").json()["bin"] == 1
    assert prices.asked == []


def test_an_unsure_scan_is_check_me_and_you_settle_it(client, scanner, prices):
    prices.now["base1-58"] = {"normal": 4}
    scanner.sees(None, "ambiguous")
    run = start(client, *VALUE)
    row = sort(client, run, "p1").json()
    assert (row["bin"], row["card"]) == (0, None)
    assert [c["name"] for c in row["candidates"]] == ["Charizard", "Pikachu"]
    settled = client.post(f"/sorter/cards/{row['id']}/settle", json={"card_id": "base1-58"}).json()
    assert (settled["bin"], settled["price"], settled["settled"]) == (1, 4, True)
    assert client.get(f"/sorter/runs/{run}").json()["counts"] == [0, 1, 0]


def test_a_card_the_machine_cut_out_is_not_looked_for(client, scanner):
    run = start(client, {})
    answer = client.post(
        f"/sorter/runs/{run}/cards",
        params={"photo_id": "p", "cut_out": True},
        files={"file": ("c.jpg", photo(), "image/jpeg")},
    )
    assert answer.json()["bin"] == 1
    assert scanner.cut_outs == [(1200, 1600)]


def test_two_photos_are_looked_at_side_by_side(client, scanner):
    """Each waits for the other, so this only ends when both run at once."""
    both, wrong = threading.Barrier(2, timeout=10), []
    plain = scanner.recognize

    def recognize(image):
        try:
            both.wait()
        except threading.BrokenBarrierError:
            wrong.append("alone")
        return plain(image)

    scanner.recognize = recognize
    run = start(client, {})

    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=client.app), base_url="http://testserver"
        ) as one_loop:
            return await asyncio.gather(*(
                one_loop.post(
                    f"/sorter/runs/{run}/cards",
                    params={"photo_id": name},
                    files={"file": ("c.jpg", photo(), "image/jpeg")},
                )
                for name in ("p1", "p2")
            ))  # fmt: skip

    rows = [reply.json() for reply in asyncio.run(send())]
    assert wrong == [] and rows[0]["id"] != rows[1]["id"]
    assert client.get(f"/sorter/runs/{run}").json()["counts"] == [0, 2]


READY = {"state": "ready", "reason": "", "run": None, "cards": 0, "check_me": 0, "per_hour": None, "bins": []}


def test_the_machine_says_which_cards_it_put_in_check_me_itself(client, scanner, prices):
    run = start(client, {})

    def moved(photo_id, why="full", run_id=run):
        body = {"status": READY, "moved": [{"run_id": run_id, "photo_id": photo_id, "why": why}]}
        return client.post("/sorter/machine", json=body).json()["heard"]

    def cards():
        return {c["photo_id"]: c for c in client.get(f"/sorter/runs/{run}/cards").json()["cards"]}

    # The photo is still being looked at: the machine has to say it again.
    assert moved("a") == [] and moved("a", run_id=99) == []
    first = sort(client, run, "a").json()
    assert first["bin"] != CHECK_ME and first["belongs_in"] is None
    assert moved("a") == ["a"] and moved("a", "late") == ["a"]
    now = cards()["a"]
    assert (now["bin"], now["reason"], now["belongs_in"]) == (CHECK_ME, "machine_full", first["bin_name"])
    assert now["card"] == first["card"]
    assert client.get(f"/sorter/runs/{run}").json()["counts"][CHECK_ME] == 1

    # Once the owner has said what it is, that stands.
    settled = client.post(f"/sorter/cards/{now['id']}/settle", json={"card_id": now["card"]["card_id"]}).json()
    assert settled["bin"] == first["bin"] and settled["belongs_in"] is None
    assert moved("a") == ["a"] and cards()["a"]["bin"] == first["bin"]
    assert client.post("/sorter/machine", json={"status": READY, "moved": [
        {"run_id": run, "photo_id": "a", "why": "bored"}]}).status_code == 422


def test_an_empty_photo_is_check_me(client, scanner):
    scanner.sees(None, "not_found", ())
    assert sort(client, start(client, {}), "p1").json()["reason"] == "no_card"


def test_an_empty_photo_can_be_left_out(client, scanner):
    scanner.sees(None, "not_found", ())
    run = start(client, {})
    empty = client.post(
        f"/sorter/runs/{run}/cards",
        params={"photo_id": "p", "skip_empty": True},
        files={"file": ("c.jpg", photo(), "image/jpeg")},
    )
    assert empty.status_code == 204
    assert client.get(f"/sorter/runs/{run}").json()["counts"] == [0, 0]


def test_the_daily_prices_are_used_without_asking_the_internet(client, database, prices):
    with database.session() as s:
        s.add(CatalogPrice(card_id="base1-4", variant="holofoil", market=300, source_updated_at="2026/12/25"))
        s.commit()
    run = start(client, *VALUE)
    assert sort(client, run, "a").json()["price"] == 300
    assert prices.asked == []
    # A dearer or cheaper version shares the number, and a photo does not show which it is.
    with database.session() as s:
        s.get(CatalogPrice, ("base1-4", "holofoil")).other_market = 0.05
        s.commit()
    row = sort(client, run, "b").json()
    assert (row["bin"], row["reason"]) == (0, "printing")
    settled = client.post(f"/sorter/cards/{row['id']}/settle",
                          json={"card_id": "base1-4", "variant": "holofoil"}).json()  # fmt: skip
    assert settled["bin"] > 0


def test_saying_which_printing_it_is(client, prices):
    prices.now["base1-4"] = {"normal": 0.1, "reverseHolofoil": 3}
    run = start(client, *VALUE)
    row = sort(client, run, "p1").json()
    assert row["reason"] == "printing"
    assert row["printings"] == [
        {"variant": "normal", "price": 0.1}, {"variant": "reverseHolofoil", "price": 3},
    ]  # fmt: skip
    settle = f"/sorter/cards/{row['id']}/settle"
    assert client.post(settle, json={"card_id": "base1-4", "variant": "gold"}).status_code == 409
    done = client.post(settle, json={"card_id": "base1-4", "variant": "reverseHolofoil"}).json()
    assert (done["bin"], done["price"]) == (1, 3)
    client.post(f"/sorter/runs/{run}/collect", json={})
    assert owned(client) == {("base1-4", "reverseHolofoil"): 1}


def test_a_correction_keeps_what_the_scanner_said(client, database):
    run = start(client, {})
    row = sort(client, run, "p1").json()
    client.post(f"/sorter/cards/{row['id']}/settle", json={"card_id": "base1-58"})
    with database.session() as s:
        kept = s.get(SortedCard, row["id"])
        assert (kept.scanned_card_id, kept.first_bin, kept.card_id) == ("base1-4", 1, "base1-58")


def test_only_the_first_copy_in_a_stack_is_one_you_do_not_have(client):
    run = start(client, {"not_owned": True}, {})
    assert [sort(client, run, p).json()["bin"] for p in ("a", "b", "c")] == [1, 2, 2]
    client.post("/collection", json={"card_id": "base1-4"})
    assert sort(client, start(client, {"not_owned": True}, {}), "a").json()["bin"] == 2


def test_adding_a_run_once_and_taking_it_back(client):
    client.post("/collection", json={"card_id": "base1-4"})
    run = start(client, {"not_owned": True}, {})
    sort(client, run, "a")
    sort(client, run, "b")
    collect = f"/sorter/runs/{run}/collect"
    assert client.post(collect, json={"bins": [1]}).json() == {"cards": 0}
    assert client.post(collect, json={}).json() == {"cards": 2}
    assert client.post(collect, json={}).json() == {"cards": 0}
    assert owned(client) == {("base1-4", "normal"): 3}
    row = client.get(f"/sorter/runs/{run}/cards").json()["cards"][0]
    assert row["in_collection"]
    settle = client.post(f"/sorter/cards/{row['id']}/settle", json={"card_id": "base1-58"})
    assert settle.status_code == 409
    assert client.post(f"/sorter/runs/{run}/uncollect").json() == {"cards": 2}
    assert owned(client) == {("base1-4", "normal"): 1}


def test_a_card_not_known_is_never_added(client, scanner):
    scanner.sees(None, "ambiguous")
    run = start(client, {})
    sort(client, run, "a")
    assert client.post(f"/sorter/runs/{run}/collect", json={}).json() == {"cards": 0}


def test_editing_or_deleting_a_setup_leaves_its_runs_alone(client):
    run = start(client, {})
    (setup,) = client.get("/sorter/setups").json()
    url = f"/sorter/setups/{setup['id']}"
    changed = client.put(url, json={"name": "New", "bins": [{"name": "x", "types": ["Water"]}]})
    assert changed.json()["name"] == "New"
    assert sort(client, run, "a").json()["bin_name"] == "b1"
    assert client.delete(url).status_code == 204
    assert client.get("/sorter/setups").json() == []
    assert [r["name"] for r in client.get("/sorter/runs").json()] == ["Mine"]


def test_the_photo_is_kept_small(client):
    row = sort(client, start(client, {}), "a").json()
    kept = client.get(f"/sorter/cards/{row['id']}/photo")
    assert max(Image.open(io.BytesIO(kept.content)).size) == 900


def test_an_unknown_card_is_refused_before_any_price_is_asked_for(client, prices):
    row = sort(client, start(client, *VALUE), "a").json()
    prices.asked.clear()
    settle = f"/sorter/cards/{row['id']}/settle"
    assert client.post(settle, json={"card_id": "../../x"}).status_code == 404
    assert prices.asked == []


def test_a_photo_name_the_app_did_not_make_is_never_opened(client, database, tmp_path):
    row = sort(client, start(client, {}), "a").json()
    (tmp_path / "secret.jpg").write_bytes(b"x")
    with database.session() as s:
        s.get(SortedCard, row["id"]).image_path = "../secret.jpg"
        s.commit()
    assert client.get(f"/sorter/cards/{row['id']}/photo").status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [{"name": " "}],
        [{"name": "x", "min_price": 5, "max_price": 5}],
        [{"name": "x", "types": ["Lava"]}],
        [{"name": "x"}] * 20,
    ],
)
def test_impossible_setups_are_refused(client, bad):
    assert client.post("/sorter/setups", json={"name": "n", "bins": bad}).status_code == 422


def test_unknown_things_are_404(client):
    assert client.post("/sorter/runs", json={"setup_id": 9}).status_code == 404
    assert client.get("/sorter/runs/9").status_code == 404
    assert sort(client, 9, "a").status_code == 404
    assert client.get("/sorter/cards/9/photo").status_code == 404
    run = start(client, {})
    assert sort(client, run, "a", b"not a photo").status_code == 400
