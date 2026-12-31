"""The Essensplaner's migrations (decision 0025); the runner itself is tested in test_db.py (shared)."""
import sqlite3

import pytest

from app import db, recipes, schema


def columns(table):
    return {r["name"] for r in db.q(f"PRAGMA table_info({table})")}


def version():
    return db.q("PRAGMA user_version")[0]["user_version"]


@pytest.fixture
def old_db(tmp_path, monkeypatch):
    """A database as created by an add-on version before migrations, with data."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path)
    for stmt in schema.SCHEMA:
        c.execute(stmt)
    c.execute("ALTER TABLE recipes ADD COLUMN rating INTEGER")  # had some ensure_column()s already
    c.execute("INSERT INTO recipes(title,servings,collection,ingredients,steps,rating) VALUES('Suppe',2,'Mittag','[]','[]',4)")
    c.commit()
    c.close()
    return path


def test_fresh_database_gets_all_migrations():
    assert version() == len(schema.MIGRATIONS)
    assert {"cleared", "note", "to_taste"} <= columns("shopping")
    assert {"rating", "servings_guessed", "tags", "notes", "facts"} <= columns("recipes")
    assert {"leftover_of", "meal", "title", "thaw"} <= columns("plan")
    assert "excluded" in columns("shopping_recipes")
    assert {"key", "name"} <= columns("pantry")


def test_old_rows_get_empty_new_columns(old_db):
    schema.init_db()
    rid = db.q("SELECT id FROM recipes")[0]["id"]
    assert db.q("SELECT tags FROM recipes") == [{"tags": None}]
    assert recipes.get_recipe(rid)["tags"] == []


def test_old_database_is_migrated_with_data_and_backup(old_db):
    schema.init_db()
    assert version() == len(schema.MIGRATIONS)
    assert db.q("SELECT title, rating, servings_guessed FROM recipes") == [{"title": "Suppe", "rating": 4, "servings_guessed": 0}]
    backup = sqlite3.connect(f"{old_db}.before-v{len(schema.MIGRATIONS)}.bak")
    assert backup.execute("PRAGMA user_version").fetchone()[0] == 0  # the state before migrating
    assert backup.execute("SELECT title FROM recipes").fetchall() == [("Suppe",)]
    backup.close()


def test_preparation_hints_move_out_of_the_note(old_db):
    import json
    c = sqlite3.connect(old_db)
    ings = [{"name": "Zwiebel", "note": "rot, fein gehackt"}, {"name": "Butter", "note": "zimmerwarm"},
            {"name": "Kümmel", "note": "gemahlen"}, {"name": "Käse", "note": "light", "prep": "gerieben"}]
    c.execute("UPDATE recipes SET ingredients=?", (json.dumps(ings),))
    c.execute("ALTER TABLE shopping ADD COLUMN note TEXT")  # as ensure_column() did before versioning
    c.execute("INSERT INTO shopping(name,note,manual) VALUES('Zwiebel','rot, fein gehackt',0)")
    c.commit()
    c.close()
    schema.init_db()
    after = json.loads(db.q("SELECT ingredients FROM recipes")[0]["ingredients"])
    assert [(i["note"], i.get("prep")) for i in after] == [
        ("rot", "fein gehackt"), (None, "zimmerwarm"), ("gemahlen", None), ("light", "gerieben")]
    assert db.q("SELECT note FROM shopping") == [{"note": "rot"}]


def test_the_plan_is_indexed_by_day_and_recipe(old_db):
    schema.init_db()
    assert {r["name"] for r in db.q("PRAGMA index_list(plan)")} >= {"plan_day", "plan_recipe_day"}
    plan = db.q("EXPLAIN QUERY PLAN SELECT max(day) FROM plan WHERE recipe_id=? AND day<=?", 1, "2026-12-21")
    assert any("plan_recipe_day" in r["detail"] for r in plan)


def test_older_recipes_are_not_tidied_yet_and_pairs_go_with_their_recipe(old_db):
    schema.init_db()
    assert db.q("SELECT tidied FROM recipes") == [{"tidied": 0}]
    [rid] = [r["id"] for r in db.q("SELECT id FROM recipes")]
    other = db.q("INSERT INTO recipes(title, ingredients, steps) VALUES('B', '[]', '[]')")
    db.q("INSERT INTO not_duplicates(a, b) VALUES(?,?)", rid, other)
    db.q("DELETE FROM recipes WHERE id=?", other)
    assert db.q("SELECT * FROM not_duplicates") == []


def test_older_recipes_are_in_one_collection(old_db):
    schema.init_db()
    assert db.q("SELECT also_in FROM recipes") == [{"also_in": None}]


def test_items_added_by_hand_wait_for_no_category(old_db):
    c = sqlite3.connect(old_db)
    c.execute("INSERT INTO shopping(name,category,manual) VALUES('Kaffee','Sonstiges',1)")
    c.execute("INSERT INTO manual_history(key,name,count) VALUES('kaffee','Kaffee',3)")
    c.commit()
    c.close()
    schema.init_db()
    assert db.q("SELECT category_pending FROM shopping") == [{"category_pending": None}]  # sorted in as before
    assert db.q("SELECT category FROM manual_history") == [{"category": None}]


def test_changes_already_applied_are_remembered(old_db):
    """Decision 0103: an existing database starts with none, each id is there once, and a restart keeps them."""
    schema.init_db()
    assert db.q("SELECT * FROM applied_changes") == []
    db.q("INSERT INTO applied_changes(id, answer) VALUES('a', '{}')")
    with pytest.raises(sqlite3.IntegrityError):
        db.q("INSERT INTO applied_changes(id, answer) VALUES('a', '{}')")
    schema.init_db()
    assert db.q("SELECT id FROM applied_changes") == [{"id": "a"}]


def test_older_recipes_have_no_seasons_yet(old_db):
    schema.init_db()
    assert db.q("SELECT seasons FROM recipes") == [{"seasons": None}]  # determined by the next bulk run (0078)


def test_list_entries_and_leftover_days_are_indexed(old_db):
    """Review BE-8: deleting a recipe finds its list entries, the week view each cook day's leftovers, by index."""
    schema.init_db()
    assert {"shopping_recipes_recipe"} <= {r["name"] for r in db.q("PRAGMA index_list(shopping_recipes)")}
    assert {"plan_leftover_of"} <= {r["name"] for r in db.q("PRAGMA index_list(plan)")}
    for sql in ("SELECT id FROM shopping_recipes WHERE recipe_id=?", "SELECT SUM(servings) FROM plan WHERE leftover_of=?"):
        assert any("USING" in r["detail"] and "INDEX" in r["detail"] for r in db.q("EXPLAIN QUERY PLAN " + sql, 1)), sql
