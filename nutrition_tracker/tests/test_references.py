"""References between tables (decision 0063): every *_id column is declared in schema.REFERENCES (or
named as pointing into the other add-on), deleting through the API leaves nothing pointing nowhere, and
a database that has such rows says so at start."""
import re
import uuid

from app import db, schema

DAY = "2026-12-21"


def id_columns():
    with db.tx() as c:
        tables = [r["name"] for r in db.run(c, "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {(t, r["name"]) for t in tables for r in db.run(c, f"PRAGMA table_info({t})") if re.search(r"_(id|of)$", r["name"])}


def orphans():
    with db.tx() as c:
        return db.orphans(c, schema.REFERENCES)


def test_every_reference_is_declared():
    declared = {(table, column) for table, column, _ in schema.REFERENCES}
    assert not declared & schema.OUTSIDE_REFERENCES
    assert id_columns() == declared | schema.OUTSIDE_REFERENCES


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_deleting_through_the_api_leaves_no_reference_behind(client, ben, make_product):
    ok(ben.get("/api/profile"))  # Ben is known
    oats, milk = make_product("Haferflocken"), make_product("Milch", kcal=64)
    recipe = ok(client.post("/api/recipes", json={"name": "Porridge", "servings": 1, "items": [
        {"product_id": oats["id"], "amount": 50}, {"product_id": milk["id"], "amount": 200, "unit": "ml"}]}))
    ok(client.put(f"/api/recipes/{recipe['id']}/sharing", json={"persons": ["u-ben"]}))
    ok(ben.put(f"/api/recipes/{recipe['id']}/favorite"))
    for person in (client, ben):
        ok(person.put(f"/api/favorites/{oats['id']}"))
        ok(person.post("/api/searched", json={"product_id": oats["id"]}))
    ok(client.put(f"/api/entries/{uuid.uuid4()}", json={"day": DAY, "time": "08:00", "product_id": oats["id"], "amount": 50}))
    ok(client.put(f"/api/entries/{uuid.uuid4()}", json={"day": DAY, "time": "09:00", "recipe_id": recipe["id"], "amount": 1,
                                                        "unit": "portion", "portion": "Portion"}))
    ok(client.put(f"/api/measurements/weight/{DAY}", json={"value": 70}))
    assert orphans() == []

    ok(client.delete(f"/api/products/{oats['id']}"))  # entries and the recipe keep their copied values
    ok(client.delete(f"/api/recipes/{recipe['id']}"))
    assert orphans() == []
    assert len(ok(client.get(f"/api/diary?day={DAY}"))["entries"]) == 2


def test_references_without_their_row_are_logged_at_start(caplog):
    db.q("INSERT INTO favorites(person_id, product_id) VALUES('u-anna', 999)")
    with caplog.at_level("WARNING", logger="nutrition_tracker.db"):
        schema.init_db()
    assert "favorites.person_id → persons: 1" in caplog.text and "favorites.product_id → products: 1" in caplog.text
