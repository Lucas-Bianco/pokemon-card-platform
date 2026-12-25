from datetime import datetime

import httpx
import pytest

from cardplatform.config import Settings
from cardplatform.daily import DailyJobs
from cardplatform.db.models import SealedProduct
from cardplatform.sealed.catalog_service import PRODUCT_TYPES, SealedCatalogService
from cardplatform.sealed.ledger import LedgerService
from cardplatform.sealed.scan_log import SealedScanLogService
from cardplatform.sealed.seed_data import SEALED_PRODUCTS
from cardplatform.sealed.tcgcsv import TcgCsvClient, _set_name, era_of, product_type, sync_sealed

GROUPS = [
    {"groupId": 1, "name": "SV: Scarlet & Violet 151", "publishedOn": "2023-09-22T00:00:00"},
    {"groupId": 2, "name": "Miscellaneous Cards & Products", "publishedOn": "2026-12-25T00:00:00"},
]


def item(id, name, *fields):
    return {"productId": id, "name": name, "url": f"https://t/{id}", "imageUrl": f"https://i/{id}",
            "imageCount": 1, "extendedData": [{"name": f, "value": "x"} for f in fields]}  # fmt: skip


def price(id, market, low=None):
    return {"productId": id, "marketPrice": market, "lowPrice": low}


@pytest.fixture
def site():
    """What the site would answer, by path. A missing path is a 500."""
    return {
        "/tcgplayer/3/groups": GROUPS,
        "/tcgplayer/3/1/products": [
            item(10, "151 Elite Trainer Box", "CardText", "UPC"),
            item(11, "151 Ultra-Premium Collection", "CardText"),
            item(12, "Mew ex", "Number", "Rarity"),
            item(13, "Code Card - 151 Elite Trainer Box", "Rarity"),
        ],
        "/tcgplayer/3/1/prices": [price(10, 210.5, 199.0), price(11, None, 900.0), price(12, 9.0)],
        "/tcgplayer/3/2/products": [item(20, "Pokémon Kanto Power Mini Tin")],
        "/tcgplayer/3/2/prices": [],
    }


@pytest.fixture
def sync(site, database):
    def answer(request):
        if request.url.path == "/last-updated.txt":
            return httpx.Response(200, text="2026-12-25T20:05:55+0000\n")
        found = site.get(request.url.path)
        return httpx.Response(500) if found is None else httpx.Response(200, json={"results": found})

    http = httpx.Client(base_url="https://tcgcsv.com", transport=httpx.MockTransport(answer))
    return lambda: sync_sealed(database.session, TcgCsvClient(http, pause=0))


def test_only_sealed_products_come_in_with_their_prices(sync, db):
    result = sync()
    assert (result.added, result.updated, result.priced, result.ok) == (3, 0, 1, True)
    etb, upc, tin = (db.get(SealedProduct, f"tcg-{i}") for i in (10, 11, 20))
    assert (etb.market_price, etb.low_price, etb.product_type) == (210.5, 199.0, "etb")
    assert (etb.era, etb.set_name) == ("Scarlet & Violet", "Scarlet & Violet 151")
    assert upc.market_price is None and upc.low_price == 900.0
    assert etb.msrp is None and etb.print_status == "unknown"
    # The group's date is the day the list was made: that is "no date", not a release.
    assert tin.released_at is None and tin.era is None


def test_a_second_sync_updates_prices_and_deletes_nothing(sync, site, db):
    sync()
    site["/tcgplayer/3/1/prices"] = [price(10, 190.0)]
    site["/tcgplayer/3/2/products"] = []
    result = sync()
    assert (result.added, result.updated) == (0, 2)
    assert db.get(SealedProduct, "tcg-10").market_price == 190.0
    assert db.get(SealedProduct, "tcg-20") is not None


def test_a_set_that_does_not_answer_keeps_its_old_price(sync, site, db):
    sync()
    del site["/tcgplayer/3/1/prices"]
    result = sync()
    assert result.failed_groups == 1
    assert db.get(SealedProduct, "tcg-10").market_price == 210.5


@pytest.mark.parametrize(
    ("typed", "found"),
    [
        ("151 etb", ["tcg-10"]),
        ("trainer 151", ["tcg-10"]),
        ("scarlet and violet 151", ["tcg-11", "tcg-10"]),
        ("ultra premium", ["tcg-11"]),
        ("UPC", ["tcg-11"]),
        ("pokemon mini tin", ["tcg-20"]),
        ("Pokémon 151", ["tcg-11", "tcg-10"]),
        ("base set", []),
    ],
)
def test_search_by_words_and_short_names(sync, db, typed, found):
    svc = SealedCatalogService(db)
    svc.ensure_seed(SEALED_PRODUCTS)
    sync()
    assert [p.slug for p in svc.search(query=typed)] == found
    assert svc.total(query=typed) == len(found)


def test_the_product_itself_comes_before_its_case_and_its_bundles(sync, site, db):
    names = ("Fossil Booster Pack Bundle", "Fossil Booster Pack Case", "Fossil Booster Pack",
             "Base Fossil Booster Pack")  # fmt: skip
    site["/tcgplayer/3/1/products"] = [item(30 + i, n) for i, n in enumerate(names)]
    sync()
    found = [p.name for p in SealedCatalogService(db).search(query="fossil booster pack")]
    assert set(found[:2]) == {names[0], names[2]}
    assert found[2:] == [names[3], names[1]]


def test_pages_do_not_overlap(sync, db):
    sync()
    svc = SealedCatalogService(db)
    pages = [svc.search(limit=1, offset=i)[0].slug for i in range(3)]
    assert len(set(pages)) == svc.total() == 3


def test_something_bought_from_the_list_is_worth_the_tcgplayer_price(sync, db):
    sync()
    log = SealedScanLogService(db)
    log.log_from_catalog("tcg-10", quantity=2, cost_per_unit=50)
    log.log_from_catalog("tcg-11", cost_per_unit=120)
    rows = {e.query: e for e in LedgerService(db, settings=Settings()).list_ledger()}
    etb, upc = rows["151 Elite Trainer Box"], rows["151 Ultra-Premium Collection"]
    assert (etb.total_current_value, etb.profit, etb.market_source) == (421.0, 321.0, "tcgplayer")
    assert etb.market_fetched_at.date().isoformat() == "2026-12-25"
    # A listing price is not a market price.
    assert upc.value_per_unit is None and upc.profit is None and not upc.valued


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Obsidian Flames Booster Box", "booster_box"),
        ("Enhanced Booster Display Box", "booster_box"),
        ("Silver Tempest Booster Box Case", "case"),
        ("Celebrations Mini Tin Display", "case"),
        ("Pokemon GO Mini Tin [Set of 5]", "tin"),
        ("Stellar Crown Booster Pack", "booster_pack"),
        ("Paldea Evolved Sleeved Booster", "booster_pack"),
        ("Delta Reign Booster Bundle", "premium_bundle"),
        ("Paldea Evolved 3 Pack Blister [Varoom]", "blister"),
        ("Ultra Prism 3 Pack Hanger Box", "collection_box"),
        ('Fossil Theme Deck - "BodyGuard"', "deck"),
        ("Hoopa V Box", "collection_box"),
        ("Vivid Voltage Build & Battle Box", "collection_box"),
        ("Sun & Moon Prerelease Kit", "other"),
    ],
)
def test_types(name, kind):
    assert product_type(name) == kind and kind in PRODUCT_TYPES


def test_eras_and_set_names():
    assert [era_of(d) for d in ("1999-10-10", "2016-11-02", "2026-11-06", None)] == [
        "Base", "XY", "Mega Evolution", None,
    ]  # fmt: skip
    assert _set_name("SV05: Temporal Forces") == "Temporal Forces"
    assert _set_name("XY - Evolutions") == "Evolutions"
    assert _set_name("ME: 30th Celebration") == "30th Celebration"
    assert _set_name("EX Team Rocket Returns") == "EX Team Rocket Returns"


def test_daily_once_a_day_and_again_when_it_failed(tmp_path):
    class Prices:
        status = type("S", (), {"failed": 0, "total": 0})

        def start(self): ...
        def wait(self): ...

    answers = [False, True, True]
    asked = []
    settings = Settings(data_dir=tmp_path)
    from cardplatform.db.session import Database

    Database(settings).create_all()
    jobs = DailyJobs(settings, Prices, lambda: asked.append(1) or answers[len(asked) - 1])
    for hour in (9, 10, 11):
        jobs.run_due(datetime(2026, 12, 25, hour))
    assert len(asked) == 2
    jobs.run_due(datetime(2026, 12, 26, 9))
    assert len(asked) == 3
