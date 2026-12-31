# Backup and restore

**Scope:** The in-app backup file of each add-on („Sichern und wiederherstellen“: `GET/POST api/backup`, `meal_planner/app/backup.py`, `nutrition_tracker/app/backup.py`, decisions 0029, 0065) and Home Assistant's own backups of `/data` (`backup: cold`, decision 0046), including how the files interact with the link between the add-ons.

**Preconditions / test data**
- Essensplaner with: ≥ 3 recipes with photos, ratings, tags, notes, „Zeiten und Nährwerte“, in ≥ 2 collections (one recipe in two collections), pantry staples, „Kein Produkt nötig“ ingredients, own products with photos and ingredient links, a plan incl. leftover day and an entry without recipe, a shopping list with checked and hand-added items, estimates.
- Ernährungstagebuch with persons Anna and Ben: entries (product, quick entry, own recipe, „Gegessen?“ from the Essensplaner), profile/goals, measurements, own recipe with photo shared with Ben, favourites.
- A second clean HA install (or the same after uninstalling with data removal) for moving.
- Location: Essensplaner → Sammlungen → ⋮ → „Sichern und wiederherstellen“; Tracker → Profil → „Sichern und wiederherstellen“.

---

### X-BAK-001 — Download the Essensplaner backup
**Priority:** P1   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** Sample data.
**Steps:**
1. Open „Sichern und wiederherstellen“ → „Datei sichern“.
2. Open the JSON.
**Expected:**
- File `essensplaner-YYYY-MM-DD.json` downloads (also in the Companion app).
- Contains `"format": "essensplaner"`, `"version": 2`, `exported`, `collections`, `pantry`, `loose`, `recipes` (with `photo` base64, `rating`, `tags`, `notes`, `facts`, `seasons`, `also_in`), `products` (with `links`, `photo`), `plan`, `shopping`, `estimates`, `manual_history`.
- Not included: to-do sync state, import jobs, Claude call log, settings.
**Automated:** `meal_planner/tests/test_api.py::test_backup_round_trip`, `meal_planner/tests/test_api.py::test_backup_has_the_plan_list_estimates_and_counts`

### X-BAK-002 — Restore into an empty Essensplaner (move to another HA)
**Priority:** P1   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** X-BAK-001 file; clean install.
**Steps:**
1. „Aus Datei wiederherstellen“ → pick the file.
**Expected:**
- Dialog closes; toast „N Rezepte hinzugefügt, M Planeinträge.“ (wording from `recipeCount`).
- Recipes with photos, ratings, tags, notes, collections (incl. a recipe in two collections), pantry, products with photos and links, plan (leftover days linked to their cook day), shopping list with checked state, estimates and frequent hand-added items are back.
**Automated:** `meal_planner/tests/test_api.py::test_backup_round_trip`, `meal_planner/tests/test_ui.py::test_backup_and_restore`

### X-BAK-003 — Restoring the same file twice adds nothing
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** X-BAK-002 / X-BAK-009 done.
**Steps:**
1. Restore the same file again in each app.
**Expected:**
- Essensplaner toast „0 Rezepte hinzugefügt, N schon vorhanden.“ (no plan part); nothing duplicated or overwritten (an edited recipe keeps its edit).
- Tracker toast „Wiederhergestellt: 0 Einträge, 0 Rezepte, 0 Produkte, 0 Messwerte.“
**Automated:** `nutrition_tracker/tests/test_backup.py::test_restoring_twice_adds_nothing_and_overwrites_nothing`

### X-BAK-004 — Partial overlap: only what's missing is added
**Priority:** P2   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** Installation already has one recipe of the file (same title and link, title differing only in case/spaces) and one plan entry same day/meal/recipe.
**Steps:**
1. Restore.
**Expected:**
- That recipe is skipped (counted as „schon vorhanden“) and the file's plan entries pointing to it are linked to the existing recipe; the same plan entry is not doubled; manual history keeps the larger count.
**Automated:** `meal_planner/tests/test_api.py::test_restore_skips_what_is_gone`

### X-BAK-005 — Older backup file (version 1, recipes only)
**Priority:** P2   **Type:** Regression
**Applies to:** Essensplaner
**Preconditions:** A version-1 file (`"version": 1`, no plan/shopping).
**Steps:**
1. Restore.
**Expected:**
- Recipes, collections, pantry, products restored; toast without plan part.
**Automated:** `meal_planner/tests/test_api.py::test_a_version_1_backup_still_restores`

### X-BAK-006 — Wrong or broken file
**Priority:** P1   **Type:** Negative
**Applies to:** both
**Preconditions:** A text file renamed `.json`; the tracker's backup; the Essensplaner's backup; a file with `"version": 3`.
**Steps:**
1. Restore each file in the Essensplaner and in the tracker.
**Expected:**
- Not JSON: Essensplaner „Die Datei ist keine Essensplaner-Sicherung.“; tracker „Die Datei ist keine Sicherung des Ernährungstagebuchs.“
- Other app's file / wrong version (422): „Die Datei ist keine gültige Essensplaner-Sicherung.“ resp. „Die Datei ist keine gültige Sicherung des Ernährungstagebuchs.“
- Message in the dialog (red text under the buttons); nothing stored.
**Automated:** `meal_planner/tests/test_api.py::test_backup_rejects_other_files`, `nutrition_tracker/tests/test_backup.py::test_backup_rejects_other_files`

### X-BAK-007 — A restore that fails halfway leaves nothing
**Priority:** P1   **Type:** Negative
**Applies to:** both
**Preconditions:** A tracker file with a recipe photo that is not a JPEG (edit the base64 to a PNG); an Essensplaner file whose products the tracker refuses (see X-BAK-012).
**Steps:**
1. Restore.
**Expected:**
- Tracker: `415` „Das Foto muss ein JPEG-Bild sein.“ shown in the dialog; no entries, recipes or pictures were added (photos are checked before anything is stored).
- No orphan files in `/data/thumbs/` from the failed attempt.
**Automated:** `nutrition_tracker/tests/test_backup.py::test_a_restore_that_fails_partway_leaves_nothing_behind`, `meal_planner/tests/test_db.py::test_what_is_undone_outside_sqlite_follows_the_transaction`

### X-BAK-008 — Download the tracker backup: only the own data
**Priority:** P1   **Type:** Security
**Applies to:** Ernährungstagebuch
**Preconditions:** Anna and Ben with data.
**Steps:**
1. As Anna: Profil → „Sichern und wiederherstellen“ → „Datei sichern“.
**Expected:**
- File `ernaehrungstagebuch-YYYY-MM-DD.json` with `"format": "ernaehrungstagebuch"`, `"version": 1`, `"person": "Anna"`, Anna's profile/goals, non-deleted entries, measurements, own recipes (with `shared_with`, photo), favourites, recipe favourites, and all products with photos.
- No Ben entries, no deleted entries, no recent searches, no sensor settings.
**Automated:** `nutrition_tracker/tests/test_backup.py::test_backup_round_trip`

### X-BAK-009 — Restore the tracker file on another installation
**Priority:** P1   **Type:** Functional
**Applies to:** Ernährungstagebuch
**Preconditions:** Anna's file; clean install; Anna logged in there.
**Steps:**
1. Restore.
**Expected:**
- Toast „Wiederhergestellt: N Einträge, M Rezepte, K Produkte, L Messwerte.“; the phone's offline copy is refreshed (days show at once).
- Products with the same EAN (or without EAN same name+brand) already there are not duplicated; profile only added if Anna had none.
**Automated:** `nutrition_tracker/tests/test_backup.py::test_backup_round_trip`, `nutrition_tracker/tests/test_ui.py::test_backup_and_restore`

### X-BAK-010 — Restoring someone else's file on the same installation
**Priority:** P2   **Type:** Edge case
**Applies to:** Ernährungstagebuch
**Preconditions:** Anna's file; same installation; Ben logged in.
**Steps:**
1. As Ben restore Anna's file.
**Expected:**
- Entries: 0 added (their ids already exist for Anna); recipes added to Ben (not shared with himself); Anna's data untouched. DOCS.md and the dialog say so („Einträge, die es hier schon gibt, auch bei einer anderen Person, kommen nicht noch einmal dazu.“).
**Automated:** `nutrition_tracker/tests/test_backup.py::test_the_file_moves_to_another_person`

### X-BAK-011 — „Gegessen?“ entries re-linked to the plan on restore
**Priority:** P2   **Type:** Integration
**Applies to:** both
**Preconditions:** Both linked; Anna's tracker file contains „Gegessen?“ entries; the Essensplaner has the same plan (same installation, or restored Essensplaner backup first).
**Steps:**
1. Delete Anna's entries (or use a clean tracker); restore Anna's tracker file while the Essensplaner runs.
2. Open the Essensplaner planner as Anna.
3. Repeat with the Essensplaner stopped.
**Expected:**
- 1: toast ends „…, N Mahlzeiten wieder mit dem Essensplaner verbunden.“ (1: „1 Mahlzeit …“).
- 2: those meals show „Gegessen“.
- 3: entries restored without link (no „verbunden“ part); planner shows „Gegessen?“.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_a_restored_diary_finds_its_plan_entries_again`, `meal_planner/tests/test_tracker.py::test_the_plan_for_the_trackers_restore`

### X-BAK-012 — Essensplaner backup/restore after the products moved
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** Both linked; products moved (X-LINK-011).
**Steps:**
1. Download the Essensplaner backup; check `products`.
2. On a clean pair of installs (both running, products page of the Essensplaner opened once) restore the Essensplaner file.
3. On another such pair stop the tracker, wait 60 s and restore the file; then start the tracker and restore it again.
4. On a clean install of the Essensplaner without the tracker restore the file; then install and start the tracker.
5. On a pair whose products moved, uninstall the tracker, wait 60 s and restore the file.
**Expected:**
- 1: `products` holds the tracker's products with the Essensplaner's ingredient `links` and photos; general foods only when an ingredient is linked to one.
- 2: the products land in the tracker (no EAN duplicates), links point to them.
- 3: the dialog says „Das Ernährungstagebuch läuft nicht. Die Produkte des Backups gehören dorthin: starte es und spiele das Backup dann noch einmal ein.“ (API: 424) and nothing is restored, no recipes either. With the tracker running, the second try restores everything as in 2. (Within 60 s of stopping it the message is „Das Ernährungstagebuch ist gerade nicht erreichbar.“, with the same result. A file without products is restored either way.)
- 4: the products never moved here, so they are restored into the Essensplaner and move to the tracker once it runs.
- 5: as in 4 (BUG-219, decision 0105).
**Automated:** `meal_planner/tests/test_tracker.py::test_backup_and_restore_after_the_move`, `meal_planner/tests/test_tracker.py::test_a_restore_the_tracker_refuses_changes_nothing`, `meal_planner/tests/test_tracker.py::test_a_restore_with_products_while_the_tracker_is_stopped_is_refused`, `meal_planner/tests/test_tracker.py::test_a_restore_before_the_move_keeps_the_products_here`, `meal_planner/tests/test_tracker.py::test_a_restore_without_the_tracker_installed_has_the_products_here`

### X-BAK-013 — Essensplaner download while the tracker is stopped
**Priority:** P3   **Type:** Negative
**Applies to:** Essensplaner
**Preconditions:** Products moved; tracker running.
**Steps:**
1. Stop the tracker and within 60 s tap „Datei sichern“.
2. Wait ≥ 60 s and tap it again.
3. Start the tracker and tap it again.
4. Uninstall the tracker and tap it again (within the first 60 s a second try may be needed).
5. On an installation whose products never moved, stop the tracker and tap it.
**Expected:**
- 1: „Das Ernährungstagebuch ist gerade nicht erreichbar.“ (424) in the dialog, or the message of step 2 if the add-on already knows; no file is saved and no error page opens.
- 2: „Das Ernährungstagebuch läuft nicht oder ist nicht erreichbar. Die Produkte für die Sicherung liegen dort: starte es und sichere dann noch einmal.“ (424) in the dialog, no file (BUG-152, decision 0104).
- 3: the file is saved, with the tracker's products.
- 4 and 5: the file is saved, with the Essensplaner's own products.
**Automated:** `meal_planner/tests/test_tracker.py::test_a_backup_while_the_tracker_is_stopped_is_refused`, `meal_planner/tests/test_tracker.py::test_a_backup_the_tracker_stops_answering_is_refused`, `meal_planner/tests/test_tracker.py::test_a_backup_without_the_tracker_installed_has_the_own_products`, `meal_planner/tests/test_tracker.py::test_a_backup_before_the_move_has_the_own_products`, `meal_planner/tests/test_ui.py::test_a_refused_backup_says_why_and_saves_no_file`

### X-BAK-014 — Restore while offline (tracker)
**Priority:** P2   **Type:** Negative
**Applies to:** Ernährungstagebuch
**Preconditions:** App open, then network off.
**Steps:**
1. „Aus Datei wiederherstellen“.
**Expected:**
- „Ohne Verbindung lässt sich nichts wiederherstellen.“ in the dialog; nothing queued.
**Automated:** none (manual only)

### X-BAK-015 — Large backup with many photos
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** ≥ 200 recipes/products with photos (file 50–150 MB).
**Steps:**
1. Download; restore on a clean install over a slow connection.
**Expected:**
- Download completes; restore completes within the 120 s client timeout or reports clearly; nothing duplicated on retry.
**Automated:** none (manual only)

### X-BAK-016 — HA full backup and restore of both add-ons
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** Sample data in both.
**Steps:**
1. Settings → System → Backups → create a full backup; watch the add-on states.
2. Change data in both apps.
3. Restore the backup.
**Expected:**
- During the backup each add-on is stopped and started again automatically (`backup: cold`); log shows a clean shutdown.
- After restore all data, photos (`/data/thumbs`) and migration `.bak` files are as at backup time; the link works again; HA option values restored.
**Automated:** none (manual only)

### X-BAK-017 — HA partial backup of one add-on
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Sample data.
**Steps:**
1. Create a partial backup with only the tracker; restore it after changing data.
**Expected:**
- Only the tracker's `/data` returns to the backup state; the Essensplaner is untouched; „Gegessen“ marks for meals whose entries are gone now show „Gegessen?“.
**Automated:** none (manual only)

### X-BAK-018 — Restore with missing thumbnails folder
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** Delete `/data/thumbs/` and restart.
**Steps:**
1. Open the apps; restore an in-app backup with photos.
**Expected:**
- Folder recreated at start; pictures that were missing show placeholders (reset at start); restored photos are written and shown.
**Automated:** none (manual only)
