import os
import tempfile

import pytest

# Must be set before app.main is imported: it creates its data folder at import time.
os.environ.setdefault("NUTRITION_TRACKER_DATA", tempfile.mkdtemp(prefix="nutrition_tracker_test_"))
os.environ.pop("ANTHROPIC_API_KEY", None)
for var in ("MEAL_PLANNER_URL", "SUPERVISOR_TOKEN"):  # no Essensplaner unless a test fakes one
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402

from app import link, llm, main, products  # noqa: E402

ANNA = {"X-Remote-User-Id": "u-anna", "X-Remote-User-Name": "anna", "X-Remote-User-Display-Name": "Anna"}
REAL_CALL_TOOL = llm.call_tool
BEN = {"X-Remote-User-Id": "u-ben", "X-Remote-User-Name": "ben", "X-Remote-User-Display-Name": "Ben"}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Fresh database and picture folder per test; no network, no LLM calls unless a test stubs them."""
    monkeypatch.setattr(main, "DB", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "THUMBS", str(tmp_path))
    main.init_db()

    def no_network(*a, **k):
        raise AssertionError("unexpected network call in test")

    monkeypatch.setattr(products.requests, "get", no_network)
    monkeypatch.setattr(link.requests, "request", no_network)
    monkeypatch.setattr(main, "PLANNER", link.Partner("nutrition_tracker", "meal_planner", 8099, "MEAL_PLANNER_URL"))
    monkeypatch.setattr(llm, "call_tool", no_network)


@pytest.fixture
def client():
    """Requests as Anna (an HA user, via the ingress headers)."""
    return TestClient(main.app, headers=ANNA)


@pytest.fixture
def ben():
    return TestClient(main.app, headers=BEN)


@pytest.fixture
def make_product(client):
    def make(name="Haferflocken", **values):
        body = {"name": name, "kcal": 370, "protein": 13.5, "carbs": 58.7, "fat": 7, **values}
        r = client.post("/api/products", json=body)
        assert r.status_code == 200, r.text
        return r.json()
    return make
