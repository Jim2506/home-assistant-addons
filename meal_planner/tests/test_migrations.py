"""Versioned schema migrations (decision 0025)."""
import sqlite3

import pytest

from app import main


def columns(table):
    return {r["name"] for r in main.q(f"PRAGMA table_info({table})")}


def version():
    return main.q("PRAGMA user_version")[0]["user_version"]


@pytest.fixture
def old_db(tmp_path, monkeypatch):
    """A database as created by an add-on version before migrations, with data."""
    path = tmp_path / "old.db"
    monkeypatch.setattr(main, "DB", str(path))
    c = sqlite3.connect(path)
    for stmt in main.SCHEMA:
        c.execute(stmt)
    c.execute("ALTER TABLE recipes ADD COLUMN rating INTEGER")  # had some ensure_column()s already
    c.execute("INSERT INTO recipes(title,servings,collection,ingredients,steps,rating) VALUES('Suppe',2,'Mittag','[]','[]',4)")
    c.commit()
    c.close()
    return path


def test_fresh_database_gets_all_migrations():
    assert version() == len(main.MIGRATIONS)
    assert {"cleared", "note", "to_taste"} <= columns("shopping")
    assert {"rating", "servings_guessed", "tags", "notes", "facts"} <= columns("recipes")
    assert {"leftover_of", "meal", "title", "thaw"} <= columns("plan")
    assert "excluded" in columns("shopping_recipes")
    assert {"key", "name"} <= columns("pantry")


def test_old_rows_get_empty_new_columns(old_db):
    main.init_db()
    rid = main.q("SELECT id FROM recipes")[0]["id"]
    assert main.q("SELECT tags FROM recipes") == [{"tags": None}]
    assert main.recipe(rid)["tags"] == []


def test_old_database_is_migrated_with_data_and_backup(old_db):
    main.init_db()
    assert version() == len(main.MIGRATIONS)
    assert main.q("SELECT title, rating, servings_guessed FROM recipes") == [{"title": "Suppe", "rating": 4, "servings_guessed": 0}]
    backup = sqlite3.connect(f"{old_db}.before-v{len(main.MIGRATIONS)}.bak")
    assert backup.execute("PRAGMA user_version").fetchone()[0] == 0  # the state before migrating
    assert backup.execute("SELECT title FROM recipes").fetchall() == [("Suppe",)]
    backup.close()


def test_migrations_run_once(old_db, monkeypatch):
    main.init_db()
    ran = []
    monkeypatch.setattr(main, "MIGRATIONS", (*main.MIGRATIONS, ("test", lambda c: ran.append(1))))
    main.init_db()
    main.init_db()
    assert ran == [1] and version() == len(main.MIGRATIONS)


def test_failed_migration_is_rolled_back(monkeypatch):
    def broken(c):
        c.execute("ALTER TABLE recipes ADD COLUMN half_done TEXT")
        raise RuntimeError("boom")

    before = version()
    monkeypatch.setattr(main, "MIGRATIONS", (*main.MIGRATIONS, ("broken", broken)))
    with pytest.raises(RuntimeError, match="boom"):
        main.migrate()
    assert version() == before
    assert "half_done" not in columns("recipes")  # DDL was part of the transaction


def test_newer_database_is_refused():
    main.q(f"PRAGMA user_version={len(main.MIGRATIONS) + 1}")
    with pytest.raises(RuntimeError, match="newer than this add-on"):
        main.init_db()


def test_no_backup_without_data(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", str(tmp_path / "new.db"))
    main.init_db()
    assert not list(tmp_path.glob("*.bak"))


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
    main.init_db()
    after = json.loads(main.q("SELECT ingredients FROM recipes")[0]["ingredients"])
    assert [(i["note"], i.get("prep")) for i in after] == [
        ("rot", "fein gehackt"), (None, "zimmerwarm"), ("gemahlen", None), ("light", "gerieben")]
    assert main.q("SELECT note FROM shopping") == [{"note": "rot"}]
