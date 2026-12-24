import httpx
import pytest

from cardplatform.config import Settings
from cardplatform.db.models import Card, CardSet
from cardplatform.db.session import Database
from cardplatform.prices.provider import PriceQuote
from cardplatform.prices.service import PriceService
from cardplatform.prices.tcgdex import (
    CardIdentity,
    FirstWithPrice,
    TcgdexProvider,
    same_name,
    set_id_candidates,
)

SET = {"cards": [{"id": "sv09-019", "localId": "019", "name": "Larvitar"}]}
CARD = {
    "pricing": {
        "tcgplayer": {
            "unit": "USD",
            "updated": "2026-12-23T20:23:12.067Z",
            "normal": {"lowPrice": 0.01, "midPrice": 0.1, "highPrice": 2, "marketPrice": 0.09},
            "reverse-holofoil": {"marketPrice": 0.25},
            "1st-edition-holofoil": {"marketPrice": None},
        },
        "cardmarket": {"unit": "EUR", "updated": "2026-12-22T01:00:00Z", "low": 0.02, "avg": 0.06, "trend": 0.05},
    }
}


def provider(monkeypatch, answers, card=CardIdentity("sv9", "19", "Larvitar")):
    """answers: path -> json body, or an int status. Anything else is a 404."""
    asked = []

    def get(url, timeout):
        path = url.split("/v2/en/")[1]
        asked.append(path)
        body = answers.get(path, 404)
        request = httpx.Request("GET", url)
        if isinstance(body, int):
            return httpx.Response(body, request=request)
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr("cardplatform.prices.tcgdex.httpx.get", get)
    return TcgdexProvider(lambda _id: card, Settings()), asked


def test_prices_keep_the_names_dates_and_currencies_already_in_use(monkeypatch):
    p, _ = provider(monkeypatch, {"sets/sv09": SET, "cards/sv09-019": CARD})
    quotes = {(q.source, q.variant): q for q in p.fetch("sv9-19")}
    assert set(quotes) == {
        ("tcgplayer", "normal"), ("tcgplayer", "reverseHolofoil"), ("cardmarket", "aggregate"),
    }  # fmt: skip
    normal = quotes["tcgplayer", "normal"]
    assert (normal.low, normal.mid, normal.high, normal.market) == (0.01, 0.1, 2, 0.09)
    assert (normal.source_updated_at, normal.via) == ("2026/12/23", "tcgdex")
    assert quotes["cardmarket", "aggregate"].market == 0.06


@pytest.mark.parametrize(
    "card", [CardIdentity("sv9", "19", "Pupitar"), CardIdentity("sv9", "20", "Larvitar")]
)
def test_a_card_that_does_not_match_gets_no_price(monkeypatch, card):
    p, asked = provider(monkeypatch, {"sets/sv09": SET, "cards/sv09-019": CARD}, card)
    assert p.fetch("x") == []
    assert not p.gave_up
    assert not any(path.startswith("cards/") for path in asked)


def test_a_price_in_the_wrong_currency_is_refused(monkeypatch):
    swapped = {"pricing": {"tcgplayer": {**CARD["pricing"]["tcgplayer"], "unit": "EUR"}}}
    p, _ = provider(monkeypatch, {"sets/sv09": SET, "cards/sv09-019": swapped})
    assert p.fetch("sv9-19") == []


def test_silence_is_a_failure_and_the_set_is_asked_for_again(monkeypatch):
    answers = {"sets/sv9": 503}
    p, asked = provider(monkeypatch, answers)
    assert p.fetch("sv9-19") == []
    assert p.gave_up and len(asked) == 3
    answers.update({"sets/sv9": 404, "sets/sv09": SET, "cards/sv09-019": CARD})
    assert p.fetch("sv9-19") and not p.gave_up


def test_a_strange_answer_is_a_failure_not_a_crash(monkeypatch):
    p, _ = provider(monkeypatch, {"sets/sv09": {"cards": [{"id": 1}]}})
    assert p.fetch("sv9-19") == [] and p.gave_up


@pytest.mark.parametrize(
    "ours, theirs",
    [("sv3pt5", "sv03.5"), ("me3", "me03"), ("xy2", "xy2"), ("base6", "lc"), ("swsh45sv", "swsh4.5sv")],
)
def test_set_ids(ours, theirs):
    assert theirs in set_id_candidates(ours)


def test_names_allow_spelling_but_not_another_card():
    for a, b in [
        ("M Charizard-EX", "M Charizard EX"), ("Empoleon LV.X", "Empoleon"),
        ("Groudon ★", "Groudon Star"), ("Basic Psychic Energy", "Psychic Energy"),
        ("Boss's Orders", "Boss's Orders (Giovanni)"), ("Pokémon Communication", "Pokemon Communication"),
    ]:  # fmt: skip
        assert same_name(a, b)
    for a, b in [("Charizard", "Charizard ex"), ("Nidoran ♂", "Nidoran ♀"), ("Mew", "Mewtwo")]:
        assert not same_name(a, b)


class Stub:
    def __init__(self, quotes=(), gave_up=False):
        self.quotes, self.gave_up, self.asked = list(quotes), gave_up, 0

    def fetch(self, card_id):
        self.asked += 1
        return self.quotes


def quote(day, market, source="tcgplayer"):
    return PriceQuote("base1-4", source, "holofoil", market=market, source_updated_at=day)


def test_the_second_source_is_only_asked_when_the_first_has_no_dollar_price():
    second = Stub([quote("2026/10/15", 954.65)])
    both = FirstWithPrice([Stub([quote("2026/12/23", 1019.67)]), second])
    assert [q.market for q in both.fetch("base1-4")] == [1019.67] and second.asked == 0
    euros = Stub([quote("2026/12/23", 372.0, "cardmarket")])
    assert FirstWithPrice([euros, second]).fetch("base1-4")[0].market == 954.65


def test_only_silence_from_every_source_counts_as_failed():
    for first, second, failed in [(True, True, True), (False, True, False), (True, False, False)]:
        both = FirstWithPrice([Stub(gave_up=first), Stub(gave_up=second)])
        both.fetch("base1-4")
        assert both.gave_up is failed


def test_an_older_price_never_replaces_a_newer_one(tmp_path):
    db = Database(Settings(data_dir=tmp_path))
    db.create_all()
    with db.session() as s:
        s.add(CardSet(id="base1", name="Base", series="Base"))
        s.add(Card(id="base1-4", set_id="base1", name="Charizard", number="4"))
        s.commit()
        assert PriceService(s, Stub([quote("2026/12/23", 1019.67)])).refresh_card("base1-4") == 1
        assert PriceService(s, Stub([quote("2026/10/15", 954.65)])).refresh_card("base1-4") == 0
        assert PriceService(s).latest_price("base1-4", "normal").market == 1019.67
    db.engine.dispose()
