"""The sorting machine reports, the app shows it, and the phone rings once."""

import http.server
import json
import threading
from base64 import urlsafe_b64encode
from types import SimpleNamespace

import http_ece
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from py_vapid import Vapid
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from cardplatform.alerts import push_hosts
from cardplatform.alerts.notify import NotificationService
from cardplatform.api import create_app, get_session
from cardplatform.db.models import Base, PushSubscription
from cardplatform.sorter.api_models import MachineStatus
from cardplatform.sorter.machine import QUIET_AFTER, MachineBoard

STATUS = {
    "state": "running", "reason": "", "run": {"id": 3, "name": "By type", "kind": "raw"},
    "cards": 12, "check_me": 1, "per_hour": 3100, "app_ok": True, "places": 16,
    "bins": [{"number": 1, "place": 1, "pile": 1, "pile_name": "Grass", "count": 11, "holds": 600,
              "full": False, "there": True, "ask": False}],
}
READY = STATUS | {"state": "ready", "run": None, "bins": []}


@pytest.fixture
def db():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(db):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    return TestClient(app)


@pytest.fixture
def rung(monkeypatch):
    told = []
    monkeypatch.setattr(
        NotificationService, "push", lambda self, title, body, **kw: told.append((body, kw["urgent"])) or True
    )
    return told


def test_the_app_shows_the_machine_and_can_only_pause_it(client, rung):
    assert client.get("/sorter/machine").json() is None
    assert client.post("/sorter/machine/pause").status_code == 409
    say = lambda s: client.post("/sorter/machine", json={"status": s, "messages": []}).json()
    assert say(STATUS) == {"heard": [], "pause": False}
    assert client.get("/sorter/machine").json()["bins"][0]["pile_name"] == "Grass"
    assert client.post("/sorter/machine/pause").status_code == 204
    assert say(STATUS)["pause"] is True
    assert say(STATUS)["pause"] is False  # once
    say(READY)
    assert client.post("/sorter/machine/pause").status_code == 409


def test_a_message_sent_twice_rings_once(client, rung):
    body = {"status": STATUS, "messages": [
        {"id": "a", "text": "Bin 1 is full. Grass now goes in bin 11.", "urgent": False, "at": 1.0},
        {"id": "b", "text": "No bin left for Grass.", "urgent": True, "at": 2.0},
    ]}
    assert client.post("/sorter/machine", json=body).json()["heard"] == ["a", "b"]
    assert client.post("/sorter/machine", json=body).json()["heard"] == ["a", "b"]
    assert rung == [("Bin 1 is full. Grass now goes in bin 11.", False), ("No bin left for Grass.", True)]


def test_a_machine_that_went_quiet_is_not_shown():
    now = [0.0]
    board = MachineBoard(clock=lambda: now[0])
    board.report(MachineStatus(**STATUS), [])
    assert board.look()
    now[0] = QUIET_AFTER + 1
    assert board.look() is None and not board.ask_pause()


def test_an_old_pause_does_not_stop_a_later_run():
    board = MachineBoard()
    board.report(MachineStatus(**STATUS), [])
    assert board.ask_pause()
    assert board.report(MachineStatus(**READY), [])[1] is False
    assert board.report(MachineStatus(**STATUS), [])[1] is False


# -- to the phone ----------------------------------------------------------------


def _b64(raw: bytes) -> str:
    return urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.fixture
def push_service(monkeypatch):
    """Stands in for Apple's or Google's, and keeps what it was sent."""
    monkeypatch.setattr(push_hosts, "is_push_service", lambda address: address.startswith("http://127.0.0.1"))
    got, answer = [], [201]

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(answer[0])
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(url=f"http://127.0.0.1:{server.server_port}/phone", got=got, answer=answer)
    server.shutdown()
    server.server_close()


def _phone(db, url):
    key, secret = ec.generate_private_key(ec.SECP256R1()), b"0123456789abcdef"
    public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    db.add(PushSubscription(endpoint=url, p256dh=_b64(public), auth=_b64(secret)))
    db.commit()
    return lambda raw: json.loads(http_ece.decrypt(raw, private_key=key, auth_secret=secret))


def _settings():
    vapid = Vapid()
    vapid.generate_keys()
    private = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    return SimpleNamespace(vapid_public_key="set", vapid_private_key=_b64(private), vapid_subject=None)


def test_a_phone_can_read_what_was_sent(db, push_service):
    read = _phone(db, push_service.url)
    assert NotificationService(db, _settings()).push("Card sorter", "Bin 4 is full.", tag="sorter")
    assert read(push_service.got[0]) == {
        "title": "Card sorter", "body": "Bin 4 is full.", "tag": "sorter", "urgent": False,
    }


def test_a_phone_that_is_gone_is_forgotten(db, push_service):
    _phone(db, push_service.url)
    push_service.answer[0] = 410
    assert not NotificationService(db, _settings()).push("Card sorter", "Done.")
    assert db.query(PushSubscription).count() == 0


def test_without_keys_nothing_is_sent_or_claimed(db, push_service):
    _phone(db, push_service.url)
    none = SimpleNamespace(vapid_public_key=None, vapid_private_key=None, vapid_subject=None)
    assert not NotificationService(db, none).push("Card sorter", "Done.")
    assert push_service.got == []


def test_a_saved_address_elsewhere_gets_nothing(db, push_service, monkeypatch):
    monkeypatch.undo()
    _phone(db, push_service.url)
    assert not NotificationService(db, _settings()).push("Card sorter", "Done.")
    assert push_service.got == []
