"""Boundaries (decision 0044): only ingress inside HA, the Essensplaner only for links and pictures,
and product pictures only from Open Food Facts."""
import io

import pytest
from fastapi.testclient import TestClient

from app import catalog, config, link, main, state
from conftest import ANNA

ESSENSPLANER = "172.30.33.4"
JPEG = b"\xff\xd8\xff\xe0fake"


class Essensplaner:
    """The partner as the Supervisor would report it."""
    def calls_from(self, ip):
        return ip == ESSENSPLANER

    def available(self):
        return False  # nothing is asked of it here

    admits = link.Partner.admits


@pytest.fixture
def in_ha(monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t0ken")
    monkeypatch.setattr(state, "PLANNER", Essensplaner())


def test_inside_home_assistant_only_ingress_is_answered(client, in_ha):
    stranger = TestClient(main.app, headers=ANNA, client=("172.30.33.66", 50000))  # made-up user headers
    for path in ("/api/profile", "/api/persons", "/", "/js/app.js"):
        r = stranger.get(path)
        assert r.status_code == 403 and r.json()["detail"] == "Nur über Home Assistant erreichbar."
    assert stranger.put("/api/sensors", json={"on": True}).status_code == 403
    assert client.get("/api/profile").status_code == 200


def test_the_watchdog_reaches_the_health_check(in_ha):
    """The Supervisor's watchdog (config.yaml) calls from the internal network, not through ingress (0046)."""
    supervisor = TestClient(main.app, client=("172.30.32.1", 50000))
    assert supervisor.get("/api/health").json() == {"ok": True}


def test_the_essensplaner_may_fetch_pictures_and_links_only(client, in_ha):
    essensplaner = TestClient(main.app, client=(ESSENSPLANER, 50000))
    assert essensplaner.get("/thumbs/p1.jpg").status_code == 404  # let through (there is no such picture)
    assert essensplaner.get("/api/link/products").status_code == 200
    assert essensplaner.get("/api/profile").status_code == 403
    assert client.get("/api/link/products").status_code == 403  # not from the browser


def test_without_home_assistant_everything_is_answered(monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    assert TestClient(main.app, client=("192.168.1.20", 50000)).get("/api/profile").status_code == 200


def picture(status=200, content=JPEG, location=None):
    r = catalog.requests.Response()
    r.status_code, r.raw = status, io.BytesIO(content)
    if location:
        r.headers["Location"] = location
    return r


def test_product_pictures_only_from_open_food_facts(monkeypatch):
    replies = {"https://images.openfoodfacts.org/a.jpg": picture(),
               "https://images.openfoodfacts.org/moved.jpg": picture(302, b"", "http://172.30.32.1/"),
               "https://images.openfoodfacts.org/big.jpg": picture(content=JPEG + b"x" * config.PHOTO_MAX_BYTES),
               "https://images.openfoodfacts.org/text": picture(content=b"<html>")}
    asked = []

    def get(url, **k):
        assert k["allow_redirects"] is False
        asked.append(url)
        return replies[url]
    monkeypatch.setattr(catalog.requests, "get", get)
    assert catalog.off_image("https://images.openfoodfacts.org/a.jpg") == JPEG
    for url in list(replies)[1:]:
        assert catalog.off_image(url) is None
    for url in ("https://evilopenfoodfacts.org/a.jpg", "http://images.openfoodfacts.org/a.jpg", "https://172.30.32.1/a.jpg", None):
        assert catalog.off_image(url) is None
    assert len(asked) == 4
