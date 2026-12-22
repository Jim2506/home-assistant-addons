"""The Ernährungstagebuch's migrations (decision 0025); the runner itself is tested in test_db.py (shared),
the integrity migrations 3 and 4 in test_integrity.py."""
import sqlite3

from app import db, schema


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


def test_the_general_foods_come_once_and_leave_own_products_alone(tmp_path, monkeypatch):
    """Decision 0079: an installation gets the general foods; an own product of the same name stays as it is,
    and one deleted later doesn't come back."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    schema.init_db()
    c = sqlite3.connect(path)
    c.execute("DELETE FROM products")
    c.execute("INSERT INTO products(name,kcal,source) VALUES('Apfel',50,'manual')")
    c.execute(f"PRAGMA user_version={[n for n, _ in schema.MIGRATIONS].index('products: general foods')}")
    c.commit()
    c.close()
    schema.init_db()
    rows = db.q("SELECT name, kcal, source, piece_grams FROM products")
    assert len(rows) == 149 and rows[0] == {"name": "Apfel", "kcal": 50, "source": "manual", "piece_grams": None}
    banana = next(r for r in rows if r["name"] == "Banane")
    assert (banana["source"], banana["kcal"], banana["piece_grams"]) == ("generic", 89, 120)
    db.q("DELETE FROM products WHERE name='Banane'")
    schema.init_db()
    assert not db.q("SELECT id FROM products WHERE name='Banane'")
