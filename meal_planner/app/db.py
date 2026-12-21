"""SQLite access and versioned migrations (decisions 0025, 0045).

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).
DB is set by the add-on's config before the first call; tests point it at a file of their own.
"""
import logging
import re
import sqlite3
from contextlib import contextmanager

DB = None  # path of the database file


@contextmanager
def tx(immediate=False):
    """One connection, one transaction: commit on success, roll back on error. immediate: take the write
    lock at the start, so what is read in it can't change before it is written (check, then insert;
    decision 0045)."""
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        with c:
            if immediate:
                c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


def run(c, sql, *a):
    """Rows as dicts for a query, else the id of an inserted row."""
    cur = c.execute(sql, a)
    return [dict(r) for r in cur.fetchall()] if cur.description else cur.lastrowid


def q(sql, *a):
    with tx() as c:
        return run(c, sql, *a)


def ensure_column(c, table, column, ddl):
    """Add a column to an existing table if it is missing (idempotent, for migrations)."""
    if column not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def autoincrement(c, table):
    """Rebuild a table with AUTOINCREMENT ids: without, SQLite gives the id of a deleted newest row to the
    next one, and what pointed to the old row (the other add-on, a diary entry) points to the new one
    (decision 0045). Columns, constraints and indexes stay as they are."""
    sql = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
    if "AUTOINCREMENT" in sql.upper():
        return
    new = re.sub(rf'^CREATE TABLE "?{table}"?\s*\(', f"CREATE TABLE {table}_new(", sql, count=1)
    assert new != sql and "id INTEGER PRIMARY KEY," in new, sql
    c.execute(new.replace("id INTEGER PRIMARY KEY,", "id INTEGER PRIMARY KEY AUTOINCREMENT,", 1))
    c.execute(f"INSERT INTO {table}_new SELECT * FROM {table}")
    indexes = [r[0] for r in c.execute("SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
    c.execute(f"DROP TABLE {table}")
    c.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
    for s in indexes:
        c.execute(s)
    if top := c.execute(f"SELECT max(id) FROM {table}").fetchone()[0]:
        c.execute("INSERT INTO sqlite_sequence(name, seq) VALUES(?, ?)", (table, top))


def schema_version(c):
    return c.execute("PRAGMA user_version").fetchone()[0]


def migrate(migrations, data_table, log=None):
    """Apply the missing migrations: (name, step(connection)) pairs, numbered from 1 by their place.
    The schema version is SQLite's PRAGMA user_version, the number applied. Each step runs in one
    transaction with its version bump. Before changing a database with rows in data_table, a copy is
    saved next to it (<db>.before-vN.bak, overwritten by the next migration to vN)."""
    log = log or logging.getLogger("db")
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)  # transactions explicit: DDL must not autocommit
    c.row_factory = sqlite3.Row
    try:
        version, latest = schema_version(c), len(migrations)
        if version > latest:
            raise RuntimeError(f"database schema v{version} is newer than this add-on (v{latest}); "
                               "install the newer add-on version or restore a backup")
        if version == latest:
            return
        if c.execute(f"SELECT EXISTS(SELECT 1 FROM {data_table})").fetchone()[0]:
            backup = sqlite3.connect(f"{DB}.before-v{latest}.bak")
            c.backup(backup)
            backup.close()
        for number, (name, step) in enumerate(migrations[version:], version + 1):
            c.execute("BEGIN IMMEDIATE")
            try:
                step(c)
                c.execute(f"PRAGMA user_version={number}")
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
            log.info("migration %d applied: %s", number, name)
    finally:
        c.close()


def create(schema, migrations, data_table, log=None):
    """Tables as first created (schema: CREATE TABLE IF NOT EXISTS statements), then the migrations."""
    with tx() as c:
        for stmt in schema:
            c.execute(stmt)
    migrate(migrations, data_table, log)
