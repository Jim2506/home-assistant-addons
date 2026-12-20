import json
import os
import tempfile

import pytest

# Must be set before app.main is imported: it creates its data folder at import time.
os.environ.setdefault("MEAL_PLANNER_DATA", tempfile.mkdtemp(prefix="meal_planner_test_"))

from fastapi.testclient import TestClient  # noqa: E402

from app import importer, main  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Fresh database and thumbnail folder per test; no network, no LLM calls unless a test stubs them."""
    monkeypatch.setattr(main, "DB", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "THUMBS", str(tmp_path))
    monkeypatch.setattr(main, "OPTS", {})
    monkeypatch.setattr(main, "SESSION_COOKIES", str(tmp_path / "instagram_session.txt"))
    main.init_db()

    def no_network(*a, **k):
        raise AssertionError("unexpected network call in test")

    monkeypatch.setattr(importer.requests, "get", no_network)
    monkeypatch.setattr(importer, "extract_recipe", no_network)
    monkeypatch.setattr(importer, "estimate_facts", no_network)
    monkeypatch.setattr(importer, "fetch_caption", no_network)
    monkeypatch.setattr(importer, "estimate_ingredients", no_network)
    monkeypatch.setattr(importer, "read_product", no_network)
    monkeypatch.setattr(importer, "read_barcode", no_network)


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def make_recipe():
    """Insert a recipe directly. ings: (name, amount, unit, category) tuples."""
    def make(title="Rezept", servings=2, ings=(), steps=("Kochen",)):
        return main.q(
            "INSERT INTO recipes(title,servings,ingredients,steps) VALUES(?,?,?,?)",
            title, servings,
            json.dumps([{"name": n, "amount": a, "unit": u, "category": c} for n, a, u, c in ings]),
            json.dumps(list(steps)),
        )
    return make
