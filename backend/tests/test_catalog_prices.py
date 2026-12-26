import pytest

from cardplatform.db.models import Card, CardSet, PriceSnapshot
from cardplatform.prices.catalog_prices import name_of, number_of, save
from cardplatform.prices.service import PriceService

TODAY = "2026-12-25T20:05:55+0000"


def product(id, name, number):
    return {"productId": id, "name": name, "extendedData": [{"name": "Number", "value": number}]}


def price(id, market, kind="Normal"):
    return {"productId": id, "marketPrice": market, "lowPrice": 0, "midPrice": 1, "highPrice": 2,
            "subTypeName": kind}  # fmt: skip


@pytest.fixture
def cards(db):
    db.add_all([CardSet(id="a", name="A"), CardSet(id="b", name="B")])
    for id, number, name in (
        ("a-1", "1", "Pikachu"), ("a-2", "2", "Mewtwo-EX"), ("a-3", "3", "Snivy"),
        ("a-4", "4", "Eevee"), ("b-1", "1", "Pikachu"), ("b-2", "2", "Raichu"),
    ):  # fmt: skip
        db.add(Card(id=id, set_id=id[0], number=number, name=name))
    db.commit()
    return db


SET_A = (
    {"groupId": 1, "name": "A"},
    [
        product(1, "Pikachu", "001/100"),
        product(2, "Mewtwo EX (Full Art)", "2/100"),
        product(3, "Snivy", "3/100"),
        product(4, "Snivy (Master Ball Pattern)", "3/100"),
        product(5, "Eevee (Staff)", "4/100"),
        product(6, "Eevee (Prerelease)", "4/100"),
    ],
    [price(1, 0.1), price(1, 0.5, "Reverse Holofoil"), price(2, 30, "Holofoil"), price(3, 0.2),
     price(4, 45, "Holofoil"), price(5, 9), price(6, 3)],
)  # fmt: skip


def market(db, card_id, variant="normal"):
    found = PriceService(db).latest_price(card_id, variant)
    return found and found.market


def test_a_card_is_priced_when_number_name_and_version_are_clear(cards):
    assert save(cards, [SET_A], TODAY) == 3
    assert market(cards, "a-1") == 0.1 and market(cards, "a-1", "reverseHolofoil") == 0.5
    assert market(cards, "a-2") == 30  # only ever a holo, so "normal" means that one
    assert market(cards, "a-3") == 0.2 and PriceService(cards).other_version("a-3") == 45
    assert market(cards, "a-4") is None  # a staff and a prerelease card, and no plain one
    assert market(cards, "b-1") is None  # same number and name, in another set
    assert not cards.new


def test_a_deck_of_reprints_prices_nothing(cards):
    deck = (
        {"groupId": 2, "name": "Decks"},
        [product(9, "Raichu", "2/9"), product(10, "Mew", "7/9"), product(11, "Abra", "8/9")],
        [price(9, 99)],
    )
    assert save(cards, [deck], TODAY) == 0


def test_the_newer_price_wins_and_a_missing_one_never_becomes_zero(cards):
    cards.add(PriceSnapshot(card_id="a-1", source="tcgplayer", variant="normal", market=7,
                            source_updated_at="2026/12/26"))  # fmt: skip
    save(cards, [SET_A], TODAY)
    assert market(cards, "a-1") == 7
    save(cards, [SET_A], "2026-12-27T20:00:00+0000")
    assert market(cards, "a-1") == 0.1
    nothing = (SET_A[0], SET_A[1], [price(1, 0), price(2, None, "Holofoil")])
    save(cards, [nothing], "2026-12-28T20:00:00+0000")
    assert market(cards, "a-1") == 7 and market(cards, "a-2") is None
    assert market(cards, "a-3") == 0.2  # not in the list any more: the last price, with its date


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [("Pokédex", "Pokedex"), ("Mew δ", "Mew (Delta Species)"), ("Mr. Mime", "Mr. Mime - 12/99"),
     ("Kyurem-EX", "Kyurem EX - 25/99"), ("Ho-Oh", "Ho-Oh (Secret)")],
)  # fmt: skip
def test_names_agree(ours, theirs):
    assert name_of(ours) == name_of(theirs)


def test_numbers_agree():
    assert number_of("SWSH004") == "swsh4" and number_of("010/102") == number_of("10")
