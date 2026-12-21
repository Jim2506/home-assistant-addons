"""References between tables (decision 0063): every *_id column is declared in schema.REFERENCES (or
named as pointing into the other add-on), deleting through the API leaves nothing pointing nowhere, and
a database that has such rows says so at start."""
import re

from app import db, schema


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


def test_deleting_through_the_api_leaves_no_reference_behind(client, make_recipe):
    soup = make_recipe("Suppe", ings=[("Möhre", 2, "Stück", "Obst & Gemüse")])
    pasta = make_recipe("Pasta", ings=[("Nudeln", 250, "g", "Trockenwaren")])
    cook = client.post("/api/plan", json={"day": "2026-12-22", "recipe_id": soup}).json()["id"]
    assert client.post("/api/plan", json={"day": "2026-12-23", "recipe_id": soup, "leftover_of": cook}).status_code == 200
    other = client.post("/api/plan", json={"day": "2026-12-24", "recipe_id": pasta}).json()["id"]
    for body in ({"plan_id": cook}, {"plan_id": other}, {"recipe_id": pasta}):
        assert client.post("/api/shopping/recipes", json=body).status_code == 200
    product = client.post("/api/products", json={"name": "Spaghetti", "kcal": 360, "protein": 12, "carbs": 70, "fat": 2}).json()
    assert client.put("/api/ingredients/product", json={"name": "Nudeln", "product_id": product["id"]}).status_code == 200
    assert orphans() == []

    assert client.delete(f"/api/plan/{cook}").status_code == 200  # the leftover day becomes an ordinary meal
    assert client.delete(f"/api/recipes/{pasta}").status_code == 200  # its plan entry and list recipes go with it
    assert client.delete(f"/api/products/{product['id']}").status_code == 200
    assert orphans() == []
    assert [p["title"] for p in client.get("/api/plan?start=2026-12-21&days=7").json()] == ["Suppe"]


def test_references_without_their_row_are_logged_at_start(caplog):
    db.q("INSERT INTO plan(day, recipe_id, servings) VALUES('2026-12-22', 999, 2)")
    with caplog.at_level("WARNING", logger="meal_planner.db"):
        schema.init_db()
    assert "plan.recipe_id → recipes: 1" in caplog.text
