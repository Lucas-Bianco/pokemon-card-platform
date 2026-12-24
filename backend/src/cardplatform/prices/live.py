"""The price source the running app uses: TCGdex, then pokemontcg.io for what it lacks."""

from __future__ import annotations

from cardplatform.db.models import Card
from cardplatform.db.session import Database
from cardplatform.prices.pokemontcg import PokemonTcgIoProvider
from cardplatform.prices.tcgdex import CardIdentity, FirstWithPrice, TcgdexProvider


def live_provider(db: Database) -> FirstWithPrice:
    def identify(card_id: str) -> CardIdentity | None:
        with db.session() as session:
            card = session.get(Card, card_id)
            return CardIdentity(card.set_id, card.number, card.name) if card else None

    return FirstWithPrice([TcgdexProvider(identify, db.settings), PokemonTcgIoProvider(db.settings)])
