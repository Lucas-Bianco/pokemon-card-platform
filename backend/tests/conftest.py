import os

import pytest
from sqlalchemy.orm import Session

from cardplatform.config import Settings, settings as shared_settings
from cardplatform.db.session import Database


@pytest.fixture(autouse=True)
def _no_ambient_cardplatform_env(monkeypatch):
    """Keep this machine's CARDPLATFORM_* env vars and .env file out of the tests.

    The shared settings were read at import, so the one switch in them that acts on real
    data by itself is turned off here."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setattr(shared_settings, "daily_jobs", False)
    monkeypatch.setattr(shared_settings, "warm_start", False)
    for key in list(os.environ):
        if key.startswith("CARDPLATFORM_"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def database(tmp_path):
    db = Database(Settings(data_dir=tmp_path))
    db.create_all()
    return db


@pytest.fixture
def engine(database):
    return database.engine


@pytest.fixture
def db(database) -> Session:
    with database.session() as session:
        yield session
