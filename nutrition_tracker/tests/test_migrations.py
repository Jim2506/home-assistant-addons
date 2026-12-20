"""The Ernährungstagebuch's migrations (decision 0025); the runner itself is tested in test_db.py (shared),
the integrity migrations 3 and 4 in test_integrity.py."""
import sqlite3

from app import db, main


def test_migration_adds_recipe_id_to_entries(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path)
    for stmt in main.SCHEMA:
        if "recipe" not in stmt:  # the tables of 0.1.x
            c.execute(stmt)
    c.execute("INSERT INTO entries(id,person_id,day,time,slot,name,kcal) VALUES('e1','u-anna','2026-12-21','08:00','morning','Apfel',52)")
    c.commit()
    c.close()
    main.init_db()
    assert main.q("PRAGMA user_version")[0]["user_version"] == len(main.MIGRATIONS)
    assert main.q("SELECT name, recipe_id FROM entries") == [{"name": "Apfel", "recipe_id": None}]
    assert (tmp_path / f"old.db.before-v{len(main.MIGRATIONS)}.bak").is_file()


def test_migration_adds_the_planner_columns(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setattr(db, "DB", str(path))
    c = sqlite3.connect(path)
    for stmt in main.SCHEMA:
        c.execute(stmt)
    c.execute("ALTER TABLE entries ADD COLUMN recipe_id INTEGER")
    c.execute("PRAGMA user_version=1")  # as left by 0.2.0 - 0.4.0
    c.execute("INSERT INTO entries(id,person_id,day,time,slot,name,kcal) VALUES('e1','u-anna','2026-12-21','08:00','morning','Apfel',52)")
    c.commit()
    c.close()
    main.init_db()
    assert main.q("PRAGMA user_version")[0]["user_version"] == len(main.MIGRATIONS)
    assert main.q("SELECT name, planner_recipe_id, plan_id FROM entries") == [{"name": "Apfel", "planner_recipe_id": None, "plan_id": None}]
