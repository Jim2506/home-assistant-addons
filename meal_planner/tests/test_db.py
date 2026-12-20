"""The shared database module (app/db.py, decisions 0025, 0045, 0049): migrations with their own tables,
independent of either add-on's schema. The same file in both add-ons (tests/test_shared.py)."""
import sqlite3

import pytest

from app import db

SCHEMA = ("CREATE TABLE IF NOT EXISTS things(id INTEGER PRIMARY KEY, name TEXT)",)
STEPS = (
    ("things.size", lambda c: db.ensure_column(c, "things", "size", "size INTEGER")),
    ("things: AUTOINCREMENT", lambda c: db.autoincrement(c, "things")),
)


@pytest.fixture
def path(tmp_path, monkeypatch):
    path = tmp_path / "shared.db"
    monkeypatch.setattr(db, "DB", str(path))
    return path


def version():
    return db.q("PRAGMA user_version")[0]["user_version"]


def columns():
    return {r["name"] for r in db.q("PRAGMA table_info(things)")}


def test_a_new_database_gets_every_migration_and_no_backup(path):
    db.create(SCHEMA, STEPS, "things")
    assert version() == 2 and columns() == {"id", "name", "size"}
    assert not list(path.parent.glob("*.bak"))


def test_an_old_database_is_copied_first_and_keeps_its_rows(path):
    db.create(SCHEMA, STEPS[:1], "things")
    db.q("INSERT INTO things(name, size) VALUES('Topf', 3)")
    db.create(SCHEMA, STEPS, "things")
    assert db.q("SELECT name, size FROM things") == [{"name": "Topf", "size": 3}]
    backup = sqlite3.connect(f"{path}.before-v2.bak")
    assert backup.execute("PRAGMA user_version").fetchone()[0] == 1  # the state before migrating
    backup.close()


def test_migrations_run_once(path):
    ran = []
    steps = (*STEPS, ("count", lambda c: ran.append(1)))
    for _ in range(3):
        db.create(SCHEMA, steps, "things")
    assert ran == [1] and version() == 3


def test_a_failed_migration_is_rolled_back_with_its_ddl(path):
    def broken(c):
        c.execute("ALTER TABLE things ADD COLUMN half_done TEXT")
        raise RuntimeError("boom")

    db.create(SCHEMA, STEPS, "things")
    with pytest.raises(RuntimeError, match="boom"):
        db.migrate((*STEPS, ("broken", broken)), "things")
    assert version() == 2 and "half_done" not in columns()


def test_a_newer_database_is_refused(path):
    db.create(SCHEMA, STEPS, "things")
    db.q("PRAGMA user_version=9")
    with pytest.raises(RuntimeError, match="newer than this add-on"):
        db.create(SCHEMA, STEPS, "things")


def test_ids_are_not_given_twice_after_autoincrement(path):
    db.create(SCHEMA, STEPS[:1], "things")
    db.q("CREATE INDEX things_name ON things(name)")
    for name in ("a", "b", "c"):
        db.q("INSERT INTO things(name) VALUES(?)", name)
    db.q("DELETE FROM things WHERE name='c'")
    db.create(SCHEMA, STEPS, "things")
    db.q("DELETE FROM things WHERE name='b'")
    assert db.q("INSERT INTO things(name) VALUES('d')") == 3  # not 2: that one was deleted after the rebuild
    assert db.q("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='things'") == [{"name": "things_name"}]


def test_immediate_transactions_and_rollback(path):
    db.create(SCHEMA, STEPS, "things")
    with pytest.raises(ValueError):
        with db.tx(immediate=True) as c:
            db.run(c, "INSERT INTO things(name) VALUES('weg')")
            raise ValueError
    assert db.q("SELECT count(*) AS n FROM things") == [{"n": 0}]
