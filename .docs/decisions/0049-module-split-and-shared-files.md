# 0049: Modules instead of one main.py; shared files kept identical by a test

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0012](0012-frontend-modules.md) (frontend modules), [0025](0025-versioned-migrations.md) (migrations), [0042](0042-tracker-essensplaner-link.md) (`link.py`, the first shared file), [0044](0044-security-boundaries.md) (ingress only), the review of 2026-12-20 (ARCH-1, ARCH-2, REPO-1, TEST-5)

## Context

The review of 2026-12-20 found that the backends had grown into one file each:

- **Size:** `main.py` had 2300 lines in the Essensplaner and 1390 in the tracker. Each held:
  - options and paths;
  - schema and migrations;
  - request models;
  - the logic;
  - background jobs;
  - mutable globals;
  - every route.
- **Routes as services:** some route functions were also called as services, e.g. `recipe()`, `get_plan()` and `pantry()`.
- **Import-time work:**
  - importing `main` read the options, created folders and migrated the database;
  - tests had to patch globals before the import.
- **Link routes:** in the tracker, the partner-only `api/link/*` routes were extra decorators on the normal handlers, so the boundary lived only in a path check in a middleware.
- **Copies drifting apart:** code both add-ons need was copied and had started to drift:
  - the database helpers and migration runner;
  - Open Food Facts;
  - the dialog, toast and action code of `core.js` (the tracker had lost the `toggle` dispatcher).

  Only `link.py` was kept identical, by convention.
- **Untested migration runner:** the tracker's copy of the migration runner was barely tested.

Each add-on is built from its own folder (HA builds the image from it), so a shared package next to them would need a build step.

## Decision

- **Backend layers, the same shape in both add-ons:**
  - `main.py` puts the app together:
    - the lifespan (thumbnail folder, `init_db()`, background tasks);
    - the middlewares and the validation handler;
    - the routers;
    - the static files.
  - `routes/` has one `APIRouter` per area. Routes call services; a service is never a route function.
  - `routes/link.py` holds the partner-only `api/link/*` routes:
    - the router has its own dependency, which answers 403 with the middleware's text when `Partner.admits()` refuses the caller;
    - the middleware stays as well;
    - handlers that serve both the app and the partner are registered on both routers.
  - Services are per area:
    - Essensplaner: `recipes.py`, `plan.py`, `shopping.py`, `nutrition.py`, `jobs.py`, `product_store.py`, `tracker_bridge.py`;
    - tracker: `catalog.py`, `diary.py`, `recipes.py`, `nutrition.py`, `profiles.py`, `planner.py`, `sensor_feed.py`, `persons.py`.
  - The bottom layer:
    - `config.py`: options, the API key in the environment before `importer`/`llm` load, paths;
    - `schema.py`: tables, migrations, `init_db()`;
    - `models.py`: request bodies, `FIELD_LABELS`;
    - `state.py`: singletons such as the partner, sensors, to-do sync and jobs. Code reads them as `state.X` at call time, so the lifespan sets them and tests replace them there.
  - Nothing touches the database or the file system at import time. API tests call `init_db()` themselves, as before.
- **Shared files, byte-identical in both add-ons:**
  - backend:
    - `app/db.py`: connections, `tx(immediate)`, `ensure_column`, `autoincrement`, and the migration runner with a backup when a given table has rows;
    - `app/link.py`;
    - `app/off.py`: Open Food Facts by barcode and by name, EAN check, value checks. It now names itself as one client.
  - frontend:
    - `js/ui.js`: dialogs, `ask`, `toast`, the action dispatcher including `toggle`. `core.js` keeps each app's state and `render()` and re-exports it, so views don't change.
    - `js/api.js`, `js/photos.js`, `js/theme.js`.
  - tests: `tests/test_db.py` (the migration runner, once for both), `test_link.py`, `test_shared.py`.

  `tests/test_shared.py` (itself shared) compares each file with the other add-on's copy, ignoring line ends, and fails with "copy the changed one over". Both suites run it in CI.
- **Tests:**
  - tests patch the module where a name is looked up (`db.DB`, `state.TRACKER`, `config.THUMBS` …); `main` only gives them `app`;
  - the tracker's migration tests move to `tests/test_migrations.py`.
- **Not shared:**
  - `products.py`: each add-on does something else with products (recipe nutrition here, values of an amount there);
  - `format.js` and `icons.js` (they differ in content);
  - the conftests.

  Copying a shared folder into both build contexts would need a build step in CI. That is only worth it with prebuilt images (backlog).

## Consequences

- **No change for users:** the API, the database and the behaviour stay the same. Both apps answered the same routes and OpenAPI schema before and after, and the images build and answer `api/health`.
- **Shared files change in pairs:** a change to a shared file is made once and copied, and both add-ons get a version bump. The test catches a forgotten copy.
- **Where things go:** a new endpoint goes into the router of its area, logic into a service, a new request field into `models.py` with its label.
- **Thumbnails at startup:** the thumbnails mount doesn't check its folder at startup (`check_dir=False`), since the lifespan creates it.
