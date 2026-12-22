"""Boundaries (decision 0044): only ingress inside HA, the Essensplaner only for links and pictures (product
pictures only from Open Food Facts: tests/test_product_data.py)."""
import pytest
from fastapi.testclient import TestClient

from app import link, main, state
from conftest import ANNA

ESSENSPLANER = "172.30.33.4"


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


