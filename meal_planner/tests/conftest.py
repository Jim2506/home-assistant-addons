import json
import os
import shutil
import socket
import tempfile

import pytest
import requests

# Must be set before app.main is imported: app.config takes its data folder at import time.
os.environ.setdefault("MEAL_PLANNER_DATA", tempfile.mkdtemp(prefix="meal_planner_test_"))
for var in ("NUTRITION_TRACKER_URL", "SUPERVISOR_TOKEN"):  # no Ernährungstagebuch unless a test fakes one
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402

from app import claude, config, db, importer, link, main, off, schema, state, timers  # noqa: E402
from open_food_facts import open_food_facts, pictures_done, slow_picture  # noqa: E402, F401

REAL_ESTIMATE_INGREDIENTS = importer.estimate_ingredients


LOOPBACK = ("127.0.0.1", "::1", "localhost")
REAL_CONNECT = socket.socket.connect


def local_only(sock, address):
    """Browser tests talk to the app on localhost; everything else would be a real network call."""
    if isinstance(address, tuple) and address[0] not in LOOPBACK:
        raise AssertionError(f"unexpected network connection in test: {address}")
    return REAL_CONNECT(sock, address)


def no_transport(*a, **k):
    raise AssertionError("unexpected HTTP request in test")


TEMPLATE = {}


def fresh_database(path):
    """A new, fully migrated database at path. init_db() takes about 70 ms; it runs once per test run
    into a template, which each test gets a copy of (well under 1 ms; decision 0063)."""
    if "path" not in TEMPLATE:
        template = os.path.join(tempfile.mkdtemp(prefix="meal_planner_template_"), "template.db")
        before = db.DB
        db.DB = template
        try:
            schema.init_db()
        finally:
            db.DB = before
        TEMPLATE["path"] = template
    shutil.copyfile(TEMPLATE["path"], path)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch, request):
    """Fresh database and thumbnail folder per test; no network, no LLM calls unless a test stubs them."""
    monkeypatch.setattr(db, "DB", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "THUMBS", str(tmp_path))
    monkeypatch.setattr(config, "OPTS", {})
    fresh_database(db.DB)
    monkeypatch.setattr(config, "SESSION_COOKIES", str(tmp_path / "instagram_session.txt"))
    monkeypatch.setattr(config, "ADDON_CONFIG_COOKIES", str(tmp_path / "addon_config" / "instagram_cookies.txt"))
    claude._recent.clear()  # each test starts with a fresh minute of Claude actions
    off.forget()  # and with no Open Food Facts answers kept

    # Any request through requests, and any socket to another host, fails the test (stub what you need).
    # Live tests (pytest -m live) reach the Anthropic API through the SDK's own HTTP client, so sockets stay open.
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", no_transport)
    if request.node.get_closest_marker("live") is None:
        monkeypatch.setattr(socket.socket, "connect", local_only)

    def no_network(*a, **k):
        raise AssertionError("unexpected network call in test")

    monkeypatch.setattr(importer.requests, "get", no_network)
    monkeypatch.setattr(link.requests, "request", no_network)
    monkeypatch.setattr(state, "tracker", link.Partner("meal_planner", "nutrition_tracker", 8100, "NUTRITION_TRACKER_URL"))
    for name, service in state.services().items():  # no import, batch or cached product of another test
        monkeypatch.setattr(state, name, service)
    monkeypatch.setattr(state, "move_failed", {"at": None})
    monkeypatch.setattr(state, "cook_timers", timers.CookTimers())  # no timer of another test on the pages
    monkeypatch.setattr(importer, "extract_recipe", no_network)
    monkeypatch.setattr(importer, "estimate_facts", no_network)
    monkeypatch.setattr(importer, "fetch_caption", no_network)
    monkeypatch.setattr(importer, "estimate_ingredients", no_network)
    monkeypatch.setattr(importer, "read_product", no_network)
    monkeypatch.setattr(importer, "read_barcode", no_network)


@pytest.fixture(autouse=True)
def no_picture_left(isolated):
    """A product picture that arrives after the answer is stored in the background (feature 0007): it must not get
    into the next test's database, so the test ends only when it is done."""
    yield
    assert pictures_done(), "a product picture is still loading"


@pytest.fixture
def claude_key(monkeypatch):
    """A configured API key: the Claude routes refuse without one before counting (BUG-001). The calls
    themselves stay stubbed or blocked; not autouse, so saving a recipe doesn't start category requests."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")


@pytest.fixture
def client():
    """Requests as they come through ingress (from the Supervisor's address)."""
    return TestClient(main.app, client=(link.INGRESS_IP, 50000))


@pytest.fixture
def make_recipe():
    """Insert a recipe directly. ings: (name, amount, unit, category) tuples."""
    def make(title="Rezept", servings=2, ings=(), steps=("Kochen",), seasons=None):
        return db.q(
            "INSERT INTO recipes(title,servings,ingredients,steps,seasons) VALUES(?,?,?,?,?)",
            title, servings,
            json.dumps([{"name": n, "amount": a, "unit": u, "category": c} for n, a, u, c in ings]),
            json.dumps(list(steps)), None if seasons is None else json.dumps(seasons),
        )
    return make
