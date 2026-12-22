# Upgrade and migrations

**Scope:** Updating an installed add-on to a newer version: schema migrations (`PRAGMA user_version`, `MIGRATIONS` in each `schema.py`, runner in shared `app/db.py`, decision 0025), the backup copy before migrating, start-up repairs in `init_db()`, refusing a newer database, the reload offer in open pages, and that the slug never changes. Feature data of each app is only used as a witness that nothing was lost.

**Preconditions / test data**
- A test HA with an older version of each add-on installed (e.g. Essensplaner 0.30.x, Ernährungstagebuch 0.10.x, or any version older than the current), filled with sample data: Essensplaner ≥ 5 recipes with photos, a plan for this week, a shopping list with checked items, products; tracker ≥ 2 persons with entries, a profile, an own recipe with photo, measurements.
- Shell access to `/data` of each add-on (SSH add-on with protection mode off, or `docker exec`).
- `sqlite3` to read `PRAGMA user_version`.
- Current migration counts: Essensplaner `len(MIGRATIONS)` in `meal_planner/app/schema.py` (29 steps at 0.42.3), tracker in `nutrition_tracker/app/schema.py` (26 steps at 0.15.3); re-count in the code under test.

---

### X-MIG-001 — Update keeps all data
**Priority:** P1   **Type:** Regression
**Applies to:** both
**Preconditions:** Older version with sample data; note counts (recipes, plan entries, list items, products; tracker entries per person).
**Steps:**
1. Store → add-on → Update (with "Backup before update" ticked).
2. After start, open the apps; compare counts and spot-check photos.
**Expected:**
- All recipes, photos, plan, shopping list (checked state kept), products, tracker entries, profiles, recipes and measurements are present.
- Log lines `migration N applied: <name>` for each new step, in order, no errors.
- `sqlite3 /data/meal_planner.db "PRAGMA user_version"` equals the number of `MIGRATIONS` (same for the tracker).
**Automated:** partial: `meal_planner/tests/test_migrations.py::test_old_database_is_migrated_with_data_and_backup`, `meal_planner/tests/test_db.py::test_an_old_database_is_copied_first_and_keeps_its_rows`

### X-MIG-002 — Backup copy written before migrating
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** Older version with data (at least one row in `recipes` resp. `entries`).
**Steps:**
1. Update; list `/data`.
**Expected:**
- A file `meal_planner.db.before-vN.bak` (tracker: `nutrition_tracker.db.before-vN.bak`) exists, N = the new schema version (latest step), next to the database.
- Opening the `.bak` with sqlite3 shows the old `user_version` and all old rows.
**Automated:** `meal_planner/tests/test_db.py::test_an_old_database_is_copied_first_and_keeps_its_rows`

### X-MIG-003 — No backup copy for an empty database
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** Older version installed but no recipe (Essensplaner) / no diary entry (tracker) ever saved.
**Steps:**
1. Update; list `/data`.
**Expected:**
- Migrations are applied; no `.before-v*.bak` file is created (the check is on rows in `recipes` resp. `entries` only).
**Automated:** `meal_planner/tests/test_db.py::test_a_new_database_gets_every_migration_and_no_backup`

### X-MIG-004 — Only the two newest migration backups are kept
**Priority:** P3   **Type:** Functional
**Applies to:** both
**Preconditions:** `/data` already has `.before-v20.bak` and `.before-v25.bak` (create by copying the db and renaming, or from previous updates); an update that adds a new step.
**Steps:**
1. Update; list `/data`.
**Expected:**
- Exactly two `.before-v*.bak` files remain: the new one and the previous newest (by number); the oldest is deleted. HA backups don't grow with every update.
**Automated:** `meal_planner/tests/test_db.py::test_only_the_newest_migration_backups_are_kept`, `meal_planner/tests/test_db.py::test_a_migration_prunes_old_backups`

### X-MIG-005 — Fresh install gets the whole schema without backup
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Add-on uninstalled including data.
**Steps:**
1. Install the current version, start, check `/data`.
**Expected:**
- `user_version` = number of migrations; no `.bak`; database in WAL mode (`PRAGMA journal_mode` → `wal`, `-wal`/`-shm` files present while running).
- Tracker: the general foods (`foods.json`) are present as products after first start (log `general foods: N added, 0 updated`).
**Automated:** `meal_planner/tests/test_migrations.py::test_fresh_database_gets_all_migrations`, `meal_planner/tests/test_db.py::test_the_database_runs_in_wal_mode_with_foreign_keys`, `nutrition_tracker/tests/test_migrations.py::test_the_general_foods_come_once_and_leave_own_products_alone`

### X-MIG-006 — Restart without update runs no migration
**Priority:** P2   **Type:** Regression
**Applies to:** both
**Preconditions:** Current version running with data.
**Steps:**
1. Restart the add-on twice; check the log and `/data`.
**Expected:**
- No `migration … applied` lines; no new `.bak`; `.bak` timestamps unchanged.
**Automated:** `meal_planner/tests/test_db.py::test_migrations_run_once`

### X-MIG-007 — Downgrade with a newer database is refused, data untouched
**Priority:** P1   **Type:** Negative
**Applies to:** both
**Preconditions:** Current version with data; an HA partial backup of an older add-on version *without* its data is not possible, so simulate: `sqlite3 /data/<db> "PRAGMA user_version=999"`, then restart.
**Steps:**
1. Restart; read the log; open the panel.
2. Set the value back to the real number; restart.
**Expected:**
- Start fails; the log shows `database schema v999 is newer than this add-on (vN); install the newer add-on version or restore a backup`; the panel does not load (502 from ingress); the database file is unchanged.
- After step 2 the add-on starts normally with all data.
**Automated:** `meal_planner/tests/test_db.py::test_a_newer_database_is_refused`

### X-MIG-008 — A failing migration step is rolled back
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** Older database whose next migration will fail (e.g. lock the db file read-only: `chmod 444 /data/<db>` and the folder, or create a conflicting object the step would create). Test environment only.
**Steps:**
1. Update/start; read the log.
2. Remove the obstacle; restart.
**Expected:**
- Step 1: start fails with the SQLite error in the log; `user_version` stays at the last successful step; no half-applied DDL (table/column of the failed step absent).
- Step 2: the remaining steps apply; data intact.
**Automated:** `meal_planner/tests/test_db.py::test_a_failed_migration_is_rolled_back_with_its_ddl`

### X-MIG-009 — Interrupted imports are marked failed after a restart
**Priority:** P2   **Type:** Edge case
**Applies to:** Essensplaner
**Preconditions:** Valid key; a slow import link.
**Steps:**
1. Start an import; while it runs, restart the add-on (or update it).
2. Open the import list.
**Expected:**
- The job shows failed with „Abgebrochen: Das Add-on wurde während des Imports neu gestartet. Bitte noch einmal importieren.“
**Automated:** none (manual only)

### X-MIG-010 — Missing picture files are cleaned up at start
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** A recipe (Essensplaner) and a product (both apps) with a stored photo.
**Steps:**
1. Delete `/data/thumbs/<id>.jpg` and `/data/thumbs/p<id>.jpg` by hand.
2. Restart; open the recipe and the product.
**Expected:**
- No broken image icons: recipe `thumbnail` / product `image` reset to none; a placeholder is shown.
**Automated:** none (manual only)

### X-MIG-011 — Open page offers a reload after an update
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** App open in a browser tab and in the Companion app.
**Steps:**
1. Update the add-on while the page stays open.
2. After restart, do any action that calls the API (e.g. switch tabs).
**Expected:**
- Toast „Das Add-on wurde aktualisiert.“ with button „Neu laden“, visible up to 60 s; tapping reloads the page. It appears at most once a minute.
- Every API answer carries `X-Addon-Version: <new version>`.
**Automated:** `meal_planner/tests/test_ui.py::test_an_update_offers_a_reload`, `meal_planner/tests/test_api.py::test_api_answers_carry_the_add_on_version`, `nutrition_tracker/tests/test_api.py::test_api_answers_carry_the_add_on_version`

### X-MIG-012 — Static files are revalidated after an update
**Priority:** P2   **Type:** Regression
**Applies to:** both
**Preconditions:** Browser dev tools open.
**Steps:**
1. Load the app; inspect responses of `index.html`, `js/*.js`, `css/*.css`, `thumbs/*`.
2. Update the add-on; reload once.
**Expected:**
- Static and thumb responses carry `Cache-Control: no-cache`; JS served as `text/javascript`, CSS as `text/css`.
- After one reload, all modules are the new version (no mix; no console errors from missing exports).
- API responses are not marked `no-cache` by this middleware.
**Automated:** `meal_planner/tests/test_frontend.py::test_static_files_served_with_type_and_no_cache`, `meal_planner/tests/test_frontend.py::test_api_responses_are_not_marked_no_cache`

### X-MIG-013 — Update path keeps the slug and the data folder
**Priority:** P1   **Type:** Regression
**Applies to:** both
**Preconditions:** Older version with data.
**Steps:**
1. Update; check `ha addons info` and the `/data` mount.
**Expected:**
- Slug unchanged (`<hash>_meal_planner`, `<hash>_nutrition_tracker`); HA did not create a new add-on entry; the same `/data` is used.
**Automated:** `meal_planner/tests/test_addon.py::test_slug_never_changes`

### X-MIG-014 — Rolling back an update via the HA pre-update backup
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Update done with "Backup before update"; some data added after the update.
**Steps:**
1. Settings → System → Backups → restore the add-on's pre-update partial backup.
**Expected:**
- Older add-on version and its older database are back (data from after the update is gone, as expected); the add-on starts without the "newer schema" error.
**Automated:** none (manual only)

### X-MIG-015 — Tracker general foods updated, own changes kept
**Priority:** P3   **Type:** Regression
**Applies to:** Ernährungstagebuch
**Preconditions:** Older tracker version where a general food (e.g. „Banane“) was edited by hand.
**Steps:**
1. Update; check the products page under „Allgemeine Lebensmittel“.
**Expected:**
- New general foods are added; corrected values reach untouched foods; the hand-edited one keeps its values. Log `general foods: N added, M updated`.
**Automated:** `nutrition_tracker/tests/test_migrations.py::test_new_and_corrected_general_foods_reach_an_installation_but_not_what_it_changed`

### X-MIG-016 — Foreign-key integrity warnings after migration
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** Older database with an orphan reference created by hand (e.g. a plan row whose `recipe_id` points to a deleted recipe id, inserted with sqlite3).
**Steps:**
1. Restart; read the log.
**Expected:**
- Warning `references without their row: ['plan.recipe_id → recipes: 1']` (a list of `table.column → parent: n`); start continues.
**Automated:** partial: `meal_planner/tests/test_references.py`, `nutrition_tracker/tests/test_references.py`
