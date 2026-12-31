import os
import shutil
import socket
import tempfile

import pytest
import requests

# Must be set before app.config is imported: it takes the data folder from it.
os.environ.setdefault("NUTRITION_TRACKER_DATA", tempfile.mkdtemp(prefix="nutrition_tracker_test_"))
os.environ.pop("ANTHROPIC_API_KEY", None)
for var in ("MEAL_PLANNER_URL", "SUPERVISOR_TOKEN"):  # no Essensplaner unless a test fakes one
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402

from app import catalog, claude, config, db, link, llm, main, off, persons, products, schema, state  # noqa: E402
from open_food_facts import open_food_facts, pictures_done, slow_picture  # noqa: E402, F401

# What the app's startup (main.lifespan) makes; API tests use TestClient without it.
os.makedirs(config.THUMBS, exist_ok=True)

LOOPBACK = ("127.0.0.1", "::1", "localhost")
REAL_CONNECT = socket.socket.connect


def local_only(sock, address):
    """Browser tests talk to the app on localhost; everything else would be a real network call."""
    if isinstance(address, tuple) and address[0] not in LOOPBACK:
        raise AssertionError(f"unexpected network connection in test: {address}")
    return REAL_CONNECT(sock, address)


def no_transport(*a, **k):
    raise AssertionError("unexpected HTTP request in test")

ANNA = {"X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna", "X-Remote-User-Display-Name": "Anna"}
REAL_CALL_TOOL = llm.call_tool
BEN = {"X-Remote-User-Id": "u-ben", "X-Remote-User-Name": "ben", "X-Remote-User-Display-Name": "Ben"}


TEMPLATE = {}


def fresh_database(path):
    """A new, fully migrated database at path. init_db() takes about 70 ms; it runs once per test run
    into a template, which each test gets a copy of (well under 1 ms; decision 0063)."""
    if "path" not in TEMPLATE:
        template = os.path.join(tempfile.mkdtemp(prefix="nutrition_tracker_template_"), "template.db")
        before = db.DB
        db.DB = template
        try:
            schema.init_db()
            with db.tx() as c:  # the general foods only where a test asks for them (fixture foods)
                c.execute("DELETE FROM products WHERE source='generic'")
                c.execute("DELETE FROM foods_shipped")
                c.execute("UPDATE sqlite_sequence SET seq=0 WHERE name='products'")
        finally:
            db.DB = before
        TEMPLATE["path"] = template
    shutil.copyfile(TEMPLATE["path"], path)
    persons.seen.clear()  # what init_db() does besides the database


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Fresh database and picture folder per test; no network, no LLM calls unless a test stubs them."""
    monkeypatch.setattr(db, "DB", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "THUMBS", str(tmp_path))
    fresh_database(db.DB)
    claude._recent.clear()  # each test starts with a fresh minute of Claude actions
    off.forget()  # and with no Open Food Facts answers kept

    # Any request through requests, and any socket to another host, fails the test (stub what you need).
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", no_transport)
    monkeypatch.setattr(socket.socket, "connect", local_only)

    def no_network(*a, **k):
        raise AssertionError("unexpected network call in test")

    monkeypatch.setattr(products.requests, "get", no_network)
    monkeypatch.setattr(link.requests, "request", no_network)
    monkeypatch.setattr(state, "planner", link.Partner("nutrition_tracker", "meal_planner", 8099, "MEAL_PLANNER_URL"))
    monkeypatch.setattr(llm, "call_tool", no_network)


@pytest.fixture(autouse=True)
def no_picture_left(isolated):
    """A product picture that arrives after the answer is stored in the background (feature 0007): it must not get
    into the next test's database, so the test ends only when it is done."""
    yield
    assert pictures_done(), "a product picture is still loading"


@pytest.fixture
def claude_key(monkeypatch):
    """A configured API key: the Claude routes refuse without one before counting (BUG-001). llm.call_tool
    stays blocked; tests stub the llm functions they need."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")


@pytest.fixture
def client():
    """Requests as Anna (an HA user, via ingress: the Supervisor's address and its headers)."""
    return TestClient(main.app, headers=ANNA, client=(link.INGRESS_IP, 50000))


@pytest.fixture
def ben():
    return TestClient(main.app, headers=BEN, client=(link.INGRESS_IP, 50000))


@pytest.fixture
def foods():
    """The general foods (decision 0079), as a new installation has them."""
    with db.tx() as c:
        return catalog.sync_foods(c)[0]


@pytest.fixture
def make_product(client):
    def make(name="Haferflocken", **values):
        body = {"name": name, "kcal": 370, "protein": 13.5, "carbs": 58.7, "fat": 7, **values}
        r = client.post("/api/products", json=body)
        assert r.status_code == 200, r.text
        return r.json()
    return make
