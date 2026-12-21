# 0063: Database internals, one name key, faster and broader tests, settled yt-dlp releases

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0021](0021-ytdlp-self-update.md) (yt-dlp self-update), [0025](0025-versioned-migrations.md) (migrations), [0045](0045-data-integrity.md) (data integrity), [0049](0049-module-split-and-shared-files.md) (shared files); review findings ARCH-3, MP-12 to MP-14, NT-11, TEST-7, TEST-8, DEP-7

## Context

The review's remaining internals:

- **Data integrity by hand** (ARCH-3). There are no foreign keys, and deletes cascade in code. WAL is off although imports, syncs and sensors write next to the requests. Each `q()` opens its own connection, and a `q()` inside a `tx()` used a second connection: a write there would wait for the outer transaction's lock.
- **Names compared three ways** (MP-12): `.lower()`, `.casefold()` and SQLite's `NOCASE`. "Weißwein" and "Weisswein" matched in some places and not in others.
- **No indexes** on the plan (MP-13), and **two legacy endpoints** (MP-14).
- **Tracker details** (NT-11):
  - `last_seen` was written only once per process;
  - every write woke the sensors;
  - migration backups piled up;
  - a request without user headers fell silently to the shared person;
  - the time zone was checked once but never pinned.
- **Tests** (TEST-7, TEST-8):
  - JavaScript logic was tested only through user flows;
  - the offline suite ran `init_db()` and every migration for each test;
  - coverage was not tracked.
- **yt-dlp** (DEP-7): every installation took each new release within a day, with the Supervisor token in its environment.

## Decision

- **Database (shared `db.py`):**
  - A `tx()` inside another `tx()`, also through `q()` or a service function, uses the outer connection in a savepoint. An error undoes only the inner part, and no second connection waits for the first one's lock. The open connection sits in a `ContextVar`: each thread and request has its own.
  - `create()` switches the file to WAL. The backup stays `backup: cold` ([0046](0046-ha-fit.md)), and the WAL file is checkpointed when the last connection closes.
  - Every connection turns `PRAGMA foreign_keys` on. Existing tables have no foreign keys and keep none: adding them would mean rebuilding every table. New tables declare theirs.
  - The references between existing tables are listed in `schema.REFERENCES`. Columns that point into the other add-on are in `OUTSIDE_REFERENCES`.
  - `tests/test_references.py` checks three things:
    - every `*_id` column is listed in one of the two;
    - deleting through the API leaves no row pointing nowhere (`db.orphans()`);
    - `init_db()` logs such rows at start.
  - The delete handlers stay where they are: each entity already has one.
  - Of the migration backups (`<db>.before-vN.bak`), the newest two are kept.
- **One name key:** `names.name_key()` (strip, casefold) everywhere ingredient and item names are compared: list aggregation and rebuild, pantry, check dialog, products, merging, backup restore, the to-do sync. The shopping list's offline queue does the same in JavaScript (lowercase, ß → ss). Stored keys were `casefold()` already, so no migration is needed.
- **Plan indexes:** `plan(day)` and `plan(recipe_id, day)`, added as a migration.
- **Legacy endpoints:**
  - `PATCH api/shopping/{id}` is removed.
  - The synchronous `POST api/recipes/import` stays, documented for scripts and the tests: about thirty tests drive imports through it, and decision [0026](0026-background-import.md) kept it for scripts.
- **Tracker:**
  - `last_seen` is written once a day.
  - Only writes that change what the sensors show wake them: entries, measurements, profile, sensors and the Essensplaner's "Gegessen?". Products, recipes, favourites and searches don't: entries keep copied values.
  - Inside HA, a request without user headers logs one warning.
  - CI checks that the image resolves `TZ=Europe/Berlin`.
  - The product list stays as it is (fine at household size).
- **Tests:**
  - Each test gets a copy of a template database that `init_db()` builds once per run. The planner suite went from about 69 s to 27 s, the tracker's from 29 s to 13 s.
  - CI runs the offline suites under `coverage` and fails below 93 % (planner, 95 % today) or 92 % (tracker, 94 %). It also lists the ten slowest tests.
  - Pure frontend functions get table-driven tests: a `js` fixture in `test_ui.py` imports a module in a page of the running app and calls a function per row. This needs no Node and no build step, and one page serves a whole table. Covered so far: `format.js` (amounts, formatting, escaping), the shopping list's offline queue, and the tracker's search, slots and entry values.
- **yt-dlp:** the runtime update and the image build install only releases at least three days old (`pip --uploaded-prior-to=P3D`, pip 26.3 in the image). They use `--isolated`, which ignores `PIP_EXTRA_INDEX_URL`: HA's wheel index, which the base image adds, has no upload times, so pip would refuse the filter. yt-dlp comes from PyPI anyway. DOCS.md explains the option `update_ytdlp: false` for those who prefer the add-on's version.

## Consequences

- Code that calls `q()` inside `tx()` now writes in the outer transaction: it is undone if the outer one fails. No caller relied on the opposite.
- A new `*_id` column in an existing table fails `test_references.py` until it is declared.
- A yt-dlp fix for a fresh Instagram change arrives three days later than before.
- Coverage below the threshold fails CI. A big new untested module has to bring tests, or the threshold has to be lowered on purpose.
