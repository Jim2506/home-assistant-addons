"""SQLite access and versioned migrations (decisions 0025, 0045, 0063).

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decision 0049).
DB is set by the add-on's config before the first call; tests point it at a file of their own.
"""
import glob
import logging
import os
import re
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar

DB = None  # path of the database file
KEEP_BACKUPS = 2  # migration backups kept: the newest ones (decision 0063)

_open = ContextVar("db_connection", default=None)  # the connection of the tx() this code runs in
_undo = ContextVar("db_undo", default=None)  # what to undo outside SQLite if that tx() (or savepoint) rolls back


def connect():
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")  # enforced where a table declares them (new tables; decision 0063)
    return c


@contextmanager
def tx(immediate=False):
    """One connection, one transaction: commit on success, roll back on error. immediate: take the write
    lock at the start, so what is read in it can't change before it is written (check, then insert;
    decision 0045). Inside another tx() (also through q() or a service function) the outer connection is
    used, in a savepoint: no second connection that would wait for the first one's lock, and an error
    undoes only the inner part (decision 0063)."""
    outer, undo = _open.get(), []
    if outer is not None:
        if not outer.in_transaction:  # the outer block has only read: begin, or RELEASE would commit (review BE-2)
            outer.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        outer.execute("SAVEPOINT nested")
        undo_token = _undo.set(undo)
        try:
            yield outer
        except BaseException:
            outer.execute("ROLLBACK TO nested")
            outer.execute("RELEASE nested")
            run_undo(undo)
            raise
        finally:
            _undo.reset(undo_token)
        outer.execute("RELEASE nested")
        on_rollback(lambda: run_undo(undo))  # now the outer transaction's: undone if it rolls back
        return
    c = connect()
    token, undo_token = _open.set(c), _undo.set(undo)
    try:
        with c:
            if immediate:
                c.execute("BEGIN IMMEDIATE")
            yield c
    except BaseException:
        run_undo(undo)
        raise
    finally:
        _undo.reset(undo_token)
        _open.reset(token)
        c.close()


def on_rollback(fn):
    """fn() runs if the tx() this code runs in rolls back, e.g. removing a picture written for rows that then
    don't exist (review BE-5). Outside a tx() it never runs."""
    if (undo := _undo.get()) is not None:
        undo.append(fn)


def run_undo(undo):
    for fn in reversed(undo):
        try:
            fn()
        except Exception:  # the rollback's own error is the one to report
            logging.getLogger("db").exception("undo after a rollback failed")


def run(c, sql, *a):
    """Rows as dicts for a query, else the id of an inserted row."""
    cur = c.execute(sql, a)
    return [dict(r) for r in cur.fetchall()] if cur.description else cur.lastrowid


def q(sql, *a):
    with tx() as c:
        return run(c, sql, *a)


def orphans(c, references):
    """References that point nowhere: "table.column → parent: n" for each (table, column, parent) whose
    non-NULL values are missing from parent.id. The add-ons keep their references by hand, since SQLite
    can't add foreign keys to existing tables without rebuilding them (decision 0063)."""
    found = []
    for table, column, parent in references:
        n = c.execute(f"SELECT count(*) FROM {table} WHERE {column} IS NOT NULL "
                      f"AND {column} NOT IN (SELECT id FROM {parent})").fetchone()[0]
        if n:
            found.append(f"{table}.{column} → {parent}: {n}")
    return found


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
    saved next to it (<db>.before-vN.bak, overwritten by the next migration to vN); of these copies the
    newest KEEP_BACKUPS stay, so HA backups don't grow with every schema change."""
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
            prune_backups()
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


def prune_backups():
    """Delete all but the newest KEEP_BACKUPS migration backups (by the version in their name)."""
    def number(path):
        found = re.search(r"\.before-v(\d+)\.bak$", path)
        return int(found.group(1)) if found else -1
    for old in sorted(glob.glob(f"{glob.escape(DB)}.before-v*.bak"), key=number)[:-KEEP_BACKUPS]:
        try:
            os.remove(old)
        except OSError:
            pass


def create(schema, migrations, data_table, log=None):
    """Tables as first created (schema: CREATE TABLE IF NOT EXISTS statements), then the migrations.
    The file is switched to WAL (kept in the file): readers no longer wait for a writer, and the
    imports, syncs and sensors write next to the requests (decision 0063)."""
    with tx() as c:
        for stmt in schema:
            c.execute(stmt)
    migrate(migrations, data_table, log)
    c = sqlite3.connect(DB, timeout=15)
    try:
        c.execute("PRAGMA journal_mode=WAL")
    finally:
        c.close()
