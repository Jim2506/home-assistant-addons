"""The shared database module (app/db.py, decisions 0025, 0045, 0049, 0063): migrations with their own tables,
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
    with pytest.raises(ValueError), db.tx(immediate=True) as c:
        db.run(c, "INSERT INTO things(name) VALUES('weg')")
        raise ValueError
    assert db.q("SELECT count(*) AS n FROM things") == [{"n": 0}]


def test_only_the_newest_migration_backups_are_kept(path):
    for n in (1, 2, 3, 10):
        (path.parent / f"shared.db.before-v{n}.bak").write_bytes(b"old")
    (path.parent / "other.db.before-v1.bak").write_bytes(b"not ours")
    db.prune_backups()
    assert sorted(p.name for p in path.parent.glob("*.bak")) == ["other.db.before-v1.bak", "shared.db.before-v10.bak",
                                                                 "shared.db.before-v3.bak"]


def test_a_migration_prunes_old_backups(path):
    db.create(SCHEMA, STEPS[:1], "things")
    db.q("INSERT INTO things(name, size) VALUES('Topf', 3)")
    (path.parent / "shared.db.before-v0.bak").write_bytes(b"old")
    (path.parent / "shared.db.before-v1.bak").write_bytes(b"old")
    db.create(SCHEMA, STEPS, "things")
    assert sorted(p.name for p in path.parent.glob("*.bak")) == ["shared.db.before-v1.bak", "shared.db.before-v2.bak"]


def test_the_database_runs_in_wal_mode_with_foreign_keys(path):
    db.create(SCHEMA, STEPS, "things")
    assert db.q("PRAGMA journal_mode")[0]["journal_mode"] == "wal"
    assert db.q("PRAGMA foreign_keys")[0]["foreign_keys"] == 1


def test_a_nested_transaction_joins_the_outer_one(path):
    """q() and tx() inside a tx() use its connection: no second connection waiting for the first one's lock."""
    db.create(SCHEMA, STEPS, "things")
    with db.tx(immediate=True) as c:
        db.run(c, "INSERT INTO things(name) VALUES('Topf')")
        assert db.q("SELECT name FROM things") == [{"name": "Topf"}]  # sees the outer, uncommitted row
        with db.tx(immediate=True) as inner:
            assert inner is c
            db.run(inner, "INSERT INTO things(name) VALUES('Pfanne')")
        db.q("INSERT INTO things(name) VALUES('Sieb')")
    assert [r["name"] for r in db.q("SELECT name FROM things ORDER BY id")] == ["Topf", "Pfanne", "Sieb"]


def test_an_error_in_a_nested_transaction_undoes_only_its_part(path):
    db.create(SCHEMA, STEPS, "things")
    with db.tx() as c:
        db.run(c, "INSERT INTO things(name) VALUES('Topf')")
        with pytest.raises(ValueError), db.tx() as inner:
            db.run(inner, "INSERT INTO things(name) VALUES('Pfanne')")
            raise ValueError
    assert db.q("SELECT name FROM things") == [{"name": "Topf"}]
    with pytest.raises(ValueError), db.tx() as c:
        db.run(c, "INSERT INTO things(name) VALUES('Sieb')")
        db.q("INSERT INTO things(name) VALUES('Kelle')")
        raise ValueError
    assert db.q("SELECT name FROM things") == [{"name": "Topf"}]  # the outer error undoes the joined q() too


def test_a_nested_write_after_an_outer_read_is_undone_with_the_outer_block(path):
    """Review 2026-12-22 BE-2: before the outer block wrote, sqlite3 had no transaction open, so the savepoint
    began one and its RELEASE committed the inner write on its own."""
    db.create(SCHEMA, STEPS, "things")
    with pytest.raises(ValueError), db.tx() as c:
        db.run(c, "SELECT name FROM things")
        db.q("INSERT INTO things(name) VALUES('Topf')")
        db.run(c, "INSERT INTO things(name) VALUES('Pfanne')")
        raise ValueError
    assert db.q("SELECT name FROM things") == []


def test_what_is_undone_outside_sqlite_follows_the_transaction(path):
    """Review BE-5: on_rollback() runs when the tx() it was registered in rolls back, also from a savepoint whose
    outer block fails later; never after a commit, never outside a tx()."""
    db.create(SCHEMA, STEPS, "things")
    undone = []
    db.on_rollback(lambda: undone.append("outside"))  # no transaction: nothing to undo
    with db.tx():
        db.on_rollback(lambda: undone.append("committed"))
    with pytest.raises(ValueError), db.tx():
        db.on_rollback(lambda: undone.append("outer"))
        with db.tx():
            db.on_rollback(lambda: undone.append("inner, released"))
        with pytest.raises(KeyError), db.tx():
            db.on_rollback(lambda: undone.append("inner, rolled back"))
            raise KeyError
        raise ValueError
    assert undone == ["inner, rolled back", "inner, released", "outer"]


def test_a_failing_undo_does_not_hide_the_error(path, caplog):
    db.create(SCHEMA, STEPS, "things")

    def broken():
        raise OSError("gone")
    with pytest.raises(ValueError), db.tx():
        db.on_rollback(broken)
        raise ValueError
    assert "undo after a rollback failed" in caplog.text
