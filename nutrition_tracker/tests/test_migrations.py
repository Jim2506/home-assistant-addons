"""The Ernährungstagebuch's migrations (decision 0025); the runner itself is tested in test_db.py (shared),
the integrity migrations 3 and 4 in test_integrity.py."""
import json
import sqlite3
from pathlib import Path

from app import catalog, db, schema


def test_migration_adds_recipe_id_to_entries(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path)
    for stmt in schema.SCHEMA:
        if "recipe" not in stmt:  # the tables of 0.1.x
            c.execute(stmt)
    c.execute("INSERT INTO entries(id,person_id,day,time,slot,name,kcal) VALUES('e1','u-anna','2026-12-21','08:00','morning','Apfel',52)")
    c.commit()
    c.close()
    schema.init_db()
    assert db.q("PRAGMA user_version")[0]["user_version"] == len(schema.MIGRATIONS)
    assert db.q("SELECT name, recipe_id FROM entries") == [{"name": "Apfel", "recipe_id": None}]
    assert (tmp_path / f"old.db.before-v{len(schema.MIGRATIONS)}.bak").is_file()


def test_migration_adds_a_picture_to_recipes(tmp_path, monkeypatch):
    """Decision 0075: recipes.image, NULL for the recipes there are."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    schema.init_db()
    c = sqlite3.connect(path)
    c.execute("INSERT INTO recipes(owner_id,name,servings) VALUES('u-anna','Shake',1)")
    c.execute("ALTER TABLE recipes DROP COLUMN image")
    c.execute(f"PRAGMA user_version={[n for n, _ in schema.MIGRATIONS].index('recipes.image')}")
    c.commit()
    c.close()
    schema.init_db()
    assert db.q("SELECT name, image FROM recipes") == [{"name": "Shake", "image": None}]


def test_migration_adds_the_planner_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path)
    for stmt in schema.SCHEMA:
        c.execute(stmt)
    c.execute("ALTER TABLE entries ADD COLUMN recipe_id INTEGER")
    c.execute("PRAGMA user_version=1")  # as left by 0.2.0 - 0.4.0
    c.execute("INSERT INTO entries(id,person_id,day,time,slot,name,kcal) VALUES('e1','u-anna','2026-12-21','08:00','morning','Apfel',52)")
    c.commit()
    c.close()
    schema.init_db()
    assert db.q("PRAGMA user_version")[0]["user_version"] == len(schema.MIGRATIONS)
    assert db.q("SELECT name, planner_recipe_id, plan_id FROM entries") == [{"name": "Apfel", "planner_recipe_id": None, "plan_id": None}]


def test_migration_adds_the_last_change_to_measurements(tmp_path, monkeypatch):
    """BUG-045: measurements.change and was (the last change of the day and the value before it), NULL for
    the values there are."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    schema.init_db()
    c = sqlite3.connect(path)
    c.execute("ALTER TABLE measurements DROP COLUMN change")
    c.execute("ALTER TABLE measurements DROP COLUMN was")
    c.execute("INSERT INTO persons(id,name) VALUES('u-anna','Anna')")
    c.execute("INSERT INTO measurements(person_id,kind,day,value,updated) VALUES('u-anna','weight','2026-12-21',80,'2026-12-21T08:00:00')")
    c.execute(f"PRAGMA user_version={[n for n, _ in schema.MIGRATIONS].index('measurements.change, measurements.was')}")
    c.commit()
    c.close()
    schema.init_db()
    assert db.q("SELECT value, change, was FROM measurements") == [{"value": 80, "change": None, "was": None}]


def test_migration_turns_goals_of_0_into_no_goal(tmp_path, monkeypatch):
    """BUG-022: a goal of 0 was stored for the macros and meant "no goal" on the phone, but the sensors showed 0."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    schema.init_db()
    c = sqlite3.connect(path)
    c.execute("INSERT INTO profiles(person_id,kcal,protein,carbs,fat) VALUES('u-anna',2000,0,0,70)")
    c.execute(f"PRAGMA user_version={[n for n, _ in schema.MIGRATIONS].index('profiles: goal 0 is no goal')}")
    c.commit()
    c.close()
    schema.init_db()
    assert db.q("SELECT kcal, protein, carbs, fat FROM profiles") == [{"kcal": 2000, "protein": None, "carbs": None, "fat": 70}]


def test_the_general_foods_come_once_and_leave_own_products_alone(tmp_path, monkeypatch):
    """Decision 0079: an installation gets the general foods; an own product of the same name stays as it is,
    and one deleted later doesn't come back."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    schema.init_db()
    c = sqlite3.connect(path)
    c.execute("DELETE FROM products")
    c.execute("DELETE FROM foods_shipped")  # an installation from before the general foods
    c.execute("INSERT INTO products(name,kcal,source) VALUES('Apfel',50,'manual')")
    c.execute(f"PRAGMA user_version={[n for n, _ in schema.MIGRATIONS].index('products.bls_code')}")
    c.commit()
    c.close()
    schema.init_db()
    rows = db.q("SELECT name, kcal, source, piece_grams FROM products")
    assert len(rows) == 168 and rows[0] == {"name": "Apfel", "kcal": 50, "source": "manual", "piece_grams": None}
    banana = next(r for r in rows if r["name"] == "Banane")
    assert (banana["source"], banana["kcal"], banana["piece_grams"]) == ("generic", 79, 120)
    db.q("DELETE FROM products WHERE name='Banane'")
    schema.init_db()
    assert not db.q("SELECT id FROM products WHERE name='Banane'")


def test_new_and_corrected_general_foods_reach_an_installation_but_not_what_it_changed(tmp_path, monkeypatch):
    """Decision 0081 (review 2026-12-22 BE-1): at each start the general foods follow foods.json: a new food is
    added, a corrected one updated, but one the household edited or deleted stays as it left it."""
    monkeypatch.setattr(db, "DB", str(tmp_path / "t.db"))
    schema.init_db()
    db.q("UPDATE products SET kcal=60 WHERE name='Birne'")  # edited by the household
    db.q("DELETE FROM products WHERE name='Kiwi'")
    foods = json.loads(Path(catalog.FOODS).read_text(encoding="utf-8"))
    for food in foods:
        if food["name"] in ("Banane", "Birne", "Kiwi"):
            food["kcal"] += 1
    foods.append({**foods[0], "name": "Testfrucht", "key": "Z000001", "bls_code": "Z000001"})
    shipped = tmp_path / "foods.json"
    shipped.write_text(json.dumps(foods, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(catalog, "FOODS", str(shipped))
    schema.init_db()
    kcal = {r["name"]: r["kcal"] for r in db.q("SELECT name, kcal FROM products")}
    assert (kcal["Banane"], kcal["Birne"], "Kiwi" in kcal, kcal["Testfrucht"]) == (80, 60, False, kcal["Apfel"])
    with db.tx() as c:
        assert catalog.sync_foods(c) == (0, 0)  # nothing new at the next start
