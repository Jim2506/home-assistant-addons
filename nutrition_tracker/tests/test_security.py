"""Boundaries (decision 0044): only ingress inside HA, the Essensplaner only for links and pictures (product
pictures only from Open Food Facts: tests/test_product_data.py)."""
import re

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
    monkeypatch.setattr(state, "planner", Essensplaner())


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




def test_inside_home_assistant_a_request_without_user_is_refused_everywhere(client, in_ha):
    """Decision 0081: no HA user headers, no answer, also for the shared products (BUG-025)."""
    pid = client.post("/api/products", json={"name": "Haferflocken", "kcal": 370}).json()["id"]
    nobody = TestClient(main.app, client=(link.INGRESS_IP, 50000))
    for method, path in (("GET", "/api/products/off?text=Hafer"), ("GET", "/api/products/bls?text=Hafer"),
                         ("DELETE", f"/api/products/{pid}"), ("GET", "/api/planner/recipes"),
                         ("GET", "/api/planner/recipes/1"), ("GET", "/api/claude/usage"),
                         ("GET", "/planner/thumbs/7.jpg"), ("GET", "/thumbs/r1.jpg")):
        r = nobody.request(method, path)
        assert r.status_code == 403 and "kein Tagebuch" in r.json()["detail"], (method, path)
    assert client.get(f"/api/products/{pid}").status_code == 200  # not deleted


def test_every_browser_route_asks_who_is_asking(in_ha):
    """Every route the browser calls (api/... and the pictures planner/thumbs/... and thumbs/r....jpg) runs the
    person check first; the allow-list is the health check (the watchdog) and api/link/... (the Essensplaner's
    calls, checked by only_planner)."""
    nobody = TestClient(main.app, client=(link.INGRESS_IP, 50000), raise_server_exceptions=False)
    answered = []
    for path, methods in main.app.openapi()["paths"].items():
        if path == "/api/health" or path.startswith("/api/link/"):
            continue
        for method in methods:
            r = nobody.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path).replace("/thumbs/1", "/thumbs/1.jpg"))
            if r.status_code != 403:
                answered.append(f"{method.upper()} {path}: {r.status_code}")
    assert answered == []
