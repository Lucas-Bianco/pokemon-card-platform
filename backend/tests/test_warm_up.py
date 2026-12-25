import threading
import time

from PIL import Image

from cardplatform import api
from cardplatform.config import settings


class _Service:
    def __init__(self):
        self.persist_crops = True
        self.seen = []

    def recognize(self, image):
        self.seen.append((image.size, self.persist_crops))


def _pictures(tmp_path, monkeypatch, database, service):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(api, "_get_database", lambda: database)
    monkeypatch.setattr(api, "get_recognition_service", lambda session: service)
    settings.reference_image_dir.mkdir(parents=True, exist_ok=True)


def test_warm_up_scans_one_picture_and_keeps_nothing(tmp_path, monkeypatch, database):
    service = _Service()
    _pictures(tmp_path, monkeypatch, database, service)
    Image.new("RGB", (245, 342)).save(settings.reference_image_dir / "base1-4.png")
    api.warm_up_recognition()
    assert service.seen == [((900, 1200), False)]


def test_warm_up_without_pictures_or_with_an_error_never_raises(tmp_path, monkeypatch, database):
    service = _Service()
    _pictures(tmp_path, monkeypatch, database, service)
    api.warm_up_recognition()
    assert service.seen == []

    def broken(session):
        raise FileNotFoundError("no index")

    monkeypatch.setattr(api, "get_recognition_service", broken)
    api.warm_up_recognition()


def test_two_callers_at_once_load_the_models_once(monkeypatch):
    from cardplatform.recognition import encoder, geometry, index, ocr

    loads = []

    class Slow:
        def __init__(self):
            loads.append(1)
            time.sleep(0.05)

        def load(self):
            return self

    monkeypatch.setattr(api, "_recognition_stack", None)
    monkeypatch.setattr(encoder, "CardEncoder", Slow)
    monkeypatch.setattr(index, "CardIndex", lambda: Slow.__new__(Slow))
    monkeypatch.setattr(ocr, "CollectorNumberReader", lambda: None)
    monkeypatch.setattr(geometry, "CardVerifier", lambda: None)
    threads = [threading.Thread(target=api.get_recognition_stack) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(loads) == 1
