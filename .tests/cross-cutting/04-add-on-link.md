# Link between the two add-ons

**Scope:** How the Essensplaner and the Ernährungstagebuch find and use each other (decision 0042; shared `app/link.py`, `routes/link.py` in both, `meal_planner/app/tracker_bridge.py`, `meal_planner/app/routes/tracker.py`, `nutrition_tracker/app/planner.py`, `routes/planner.py`, `js/eaten.js`): discovery through the Supervisor, „Gegessen?“, the Essensplaner's recipes in the tracker, the tracker's products used by the Essensplaner, and behaviour when only one add-on runs or the other is stopped, restarting or updating. Feature details of the planner and diary themselves are in the per-app plans.

**Preconditions / test data**
- Both add-ons from the same repository (both `<hash>_…`), started, valid API key in the Essensplaner.
- HA users Anna and Ben; both have opened the tracker once.
- Essensplaner: recipe „Linsencurry“ with known kcal per serving (nutrition computed), recipe „Omas Suppe“ without kcal, a plan for this week with meals Frühstück/Mittag/Abend, one plan entry without recipe (title only, e.g. „Essen gehen“), two own products with photos linked to ingredients (before the first link).
- Add-on logs open.

---

### X-LINK-001 — Both installed: they find each other
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** Both started.
**Steps:**
1. Tracker → Profil.
2. Essensplaner → Planer.
3. Read both logs.
**Expected:**
- Profil shows „Verbunden mit dem Essensplaner: seine Rezepte stehen unter Rezepte, „Gegessen?“ im Planer trägt hier ein, und er nutzt diese Produkte.“
- Planner meals up to today show the chip „Gegessen?“.
- `GET api/tracker` in the Essensplaner → `{"linked": true}`.
- Logs: `nutrition_tracker found at http://<ip>:8100` and `meal_planner found at http://<ip>:8099`.
**Automated:** `meal_planner/tests/test_link.py::test_the_other_add_on_of_the_same_repository_is_found`, `meal_planner/tests/test_ui.py::test_gegessen_in_the_planner_and_the_cooking_mode`

### X-LINK-002 — Only the Essensplaner installed
**Priority:** P1   **Type:** Integration
**Applies to:** Essensplaner
**Preconditions:** Tracker not installed.
**Steps:**
1. Open Planer, cooking mode last step, Produkte und Nährwerte.
**Expected:**
- No „Gegessen?“ chips, no „Gegessen“ button in cooking mode; `api/tracker` → `{"linked": false}`.
- Products page and recipe nutrition use the Essensplaner's own products.
- No errors in the log beyond nothing found.
**Automated:** `meal_planner/tests/test_tracker.py::test_without_the_ernaehrungstagebuch_everything_stays_here`, `meal_planner/tests/test_ui.py::test_without_the_ernaehrungstagebuch_there_is_no_gegessen`

### X-LINK-003 — Only the Ernährungstagebuch installed
**Priority:** P1   **Type:** Integration
**Applies to:** Ernährungstagebuch
**Preconditions:** Essensplaner not installed.
**Steps:**
1. Open Profil, Rezepte, Eintragen → Rezepte.
**Expected:**
- No „Verbunden mit dem Essensplaner“ line; no section „Aus dem Essensplaner“; `api/planner/recipes` → `[]`.
- Everything else works.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_without_the_essensplaner_there_are_no_planner_recipes`

### X-LINK-004 — „Gegessen?“ records one portion for the person who taps
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** X-LINK-001; „Linsencurry“ planned today as Mittag.
**Steps:**
1. As Anna tap „Gegessen?“ on it.
2. Open Anna's tracker Tagebuch for today; open Ben's.
**Expected:**
- Toast „Linsencurry: 1 Portion im Ernährungstagebuch“ with „Rückgängig“; the chip becomes „Gegessen“ (`aria-pressed="true"`).
- Anna's diary has one entry „Linsencurry“, 1 Portion, slot noon (Mittag), with the recipe's kcal/protein/carbs/fat per serving and its picture (via `planner/thumbs/…`). Ben's diary is unchanged and Ben's planner shows „Gegessen?“ (not eaten) for the same meal.
**Automated:** `meal_planner/tests/test_tracker.py::test_gegessen_records_a_portion_for_the_tapping_person`, `nutrition_tracker/tests/test_planner.py::test_gegessen_records_a_portion_for_the_person`

### X-LINK-005 — Undo and tapping again
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** X-LINK-004 done.
**Steps:**
1. Tap „Rückgängig“ in the toast.
2. Tap „Gegessen?“ again, then tap the „Gegessen“ chip.
3. Tap „Rückgängig“ on the resulting toast.
**Expected:**
- 1: entry removed from the diary; chip back to „Gegessen?“; toast „Aus dem Ernährungstagebuch genommen“.
- 2: tapping „Gegessen“ removes the entry; toast „Aus dem Ernährungstagebuch genommen“ with „Rückgängig“.
- 3: entry recorded again.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_gegessen_in_the_planner_and_the_cooking_mode`

### X-LINK-006 — Double tap records only once
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** X-LINK-001; slow network (dev tools throttling "Slow 3G").
**Steps:**
1. Double-tap „Gegessen?“ quickly; also tap it in two browser tabs at once.
**Expected:**
- Exactly one diary entry for this plan entry and person (the button is disabled while the request runs; the tracker returns the existing entry for the same `plan_id`).
**Automated:** `nutrition_tracker/tests/test_planner.py::test_a_recorded_meal_copied_in_the_diary_is_not_recorded_twice`

### X-LINK-007 — Meal without known kcal asks for them
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** „Omas Suppe“ (no kcal) and „Essen gehen“ (no recipe) planned up to today.
**Steps:**
1. Tap „Gegessen?“ on „Omas Suppe“.
2. In the dialog „Wie viele kcal?“ enter `abc`, then `25000`, then `450`; tap „Eintragen“.
3. Repeat for „Essen gehen“; press Enter in the field.
**Expected:**
- Dialog text starts „Für „Omas Suppe“ sind keine kcal bekannt. Für das Ernährungstagebuch reicht eine Schätzung für eine Portion.“
- `abc` and `25000` show „Bitte die kcal als Zahl eingeben.“ (allowed 0–20000).
- 450 records an entry with 450 kcal and no macros; toast as in X-LINK-004.
**Automated:** `meal_planner/tests/test_tracker.py::test_gegessen_without_known_kcal_asks_for_them`, `nutrition_tracker/tests/test_planner.py::test_gegessen_without_recipe_is_a_portion_of_the_given_kcal`

### X-LINK-008 — Slot and time for past days and today
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Plan entries yesterday with meal Frühstück and one with no meal; one today with no meal.
**Steps:**
1. Tap „Gegessen?“ on each; check the tracker diary.
**Expected:**
- Yesterday Frühstück → slot morning, time 08:00; yesterday no meal → evening, 19:00; Mittag → 12:30; if that time isn't in the meal by the person's slot times, half an hour after the meal's start (the start itself if the meal is shorter), e.g. Mittag 13:30 with „Mittag ab“ 13:00.
- Today without meal → current time, slot by the person's slot times („Mittag ab“/„Abend ab“).
**Automated:** `nutrition_tracker/tests/test_planner.py::test_gegessen_on_another_day_uses_the_meal_or_the_evening`, `nutrition_tracker/tests/test_planner.py::test_gegessen_on_another_day_gets_a_time_inside_the_meal`

### X-LINK-009 — „Gegessen“ in cooking mode
**Priority:** P2   **Type:** Integration
**Applies to:** both
**Preconditions:** X-LINK-001.
**Steps:**
1. Open „Linsencurry“ → cooking mode → last step → „Gegessen“.
**Expected:**
- One portion recorded for today (no plan entry); toast with „Rückgängig“.
**Automated:** `meal_planner/tests/test_tracker.py::test_gegessen_from_the_cooking_mode_is_today`

### X-LINK-010 — Essensplaner recipes in the tracker
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** X-LINK-001.
**Steps:**
1. Tracker → Rezepte; Eintragen → Rezepte; search „curry“.
2. Enter „Linsencurry“ with 2 portions.
**Expected:**
- Section „Aus dem Essensplaner“ lists only recipes with known kcal („Linsencurry“ yes, „Omas Suppe“ no), with picture and kcal per portion; estimated nutrition shows „geschätzt“.
- They are entered in portions only and can't be edited in the tracker.
- Entry: 2 × values per portion.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_planner_recipes_with_values_per_portion`, `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_only_by_portions`, `nutrition_tracker/tests/test_ui.py::test_essensplaner_recipes_are_entered_by_portions`

### X-LINK-011 — Own products move to the tracker once
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** Essensplaner with two own products (photos, ingredient links) and the tracker freshly installed; one of the products has the same EAN as a tracker product.
**Steps:**
1. Start the tracker; wait ≥ 30 s (move runs 30 s after the Essensplaner's start, or on first product use).
2. Open both apps' Produkte und Nährwerte; open a recipe with a linked ingredient.
3. Restart the Essensplaner.
**Expected:**
- Log `2 products moved to the Ernährungstagebuch`; setting `products_moved` stored; the product with the same EAN uses the tracker's existing one unchanged.
- Both products pages show the same products, pictures included; recipe nutrition unchanged.
- After restart no second move.
**Automated:** `meal_planner/tests/test_tracker.py::test_own_products_move_once_with_their_links`, `nutrition_tracker/tests/test_planner.py::test_products_moved_from_the_essensplaner`

### X-LINK-012 — Products shared both ways after the move
**Priority:** P1   **Type:** Integration
**Applies to:** both
**Preconditions:** X-LINK-011 done.
**Steps:**
1. Scan a new product in the tracker; within 30 s link it to an ingredient in the Essensplaner.
2. Edit its kcal in the Essensplaner's products page.
3. Delete it in the Essensplaner.
**Expected:**
- 1: available in the Essensplaner (list cached for at most 30 s); also its general foods are offered for same-named ingredients.
- 2: the tracker shows the new value; recipe nutrition changes.
- 3: gone in the tracker too; diary entries made earlier keep their values.
**Automated:** `meal_planner/tests/test_tracker.py::test_products_are_kept_in_the_ernaehrungstagebuch`, `nutrition_tracker/tests/test_planner.py::test_the_essensplaner_uses_the_products_here`

### X-LINK-013 — Tracker stopped while the Essensplaner page is open
**Priority:** P1   **Type:** Negative
**Applies to:** Essensplaner
**Preconditions:** X-LINK-001; planner open.
**Steps:**
1. Stop the tracker.
2. Without reloading tap „Gegessen?“.
3. Reload the planner after ≥ 60 s.
4. Open Produkte und Nährwerte; add a product by hand, scan an unknown one, tick an ingredient for a product, delete one.
5. Open an own product and change its name; also keep a form „Von Hand“ filled in on a second device. Start the tracker, wait ≥ 30 s and tap „Speichern“ in both, then „Löschen“ in the first.
6. Close the first form and open the same product again from the list; change it.
**Expected:**
- 2: error toast „Das Ernährungstagebuch ist gerade nicht erreichbar.“ (HTTP 424); button usable again.
- 3: no „Gegessen?“ chips (the found address is trusted up to 60 s, a missing one 30 s).
- 4: the page shows the Essensplaner's own products as they were before the move (they stay after moving) with their old links; a notice on top says that the tracker isn't running and has to be started to add or change products. Each change is refused with „Das Ernährungstagebuch läuft nicht oder ist nicht erreichbar. Die Produkte liegen dort: starte es und versuche es dann noch einmal.“ (424): in the form or scanner, the rest as a toast; what was typed stays, the tick goes back. Package photos are refused before Claude reads them (BUG-220, decision 0105).
- 5: the new product is saved in the tracker. The opened one is refused (409) with „Die Produkte kommen jetzt aus dem Ernährungstagebuch. Es wurde nichts geändert: öffne das Produkt bitte noch einmal.“, also by „Löschen“ and by the ticks in „Für welche Zutaten?“; what was typed stays. The tracker's product with the same number (a general food such as Apfel) is unchanged.
- 6: the list is the tracker's again; the change is saved to the right product.
**Automated:** `meal_planner/tests/test_tracker.py::test_ernaehrungstagebuch_down_shows_no_marks`, `meal_planner/tests/test_tracker.py::test_product_changes_while_the_tracker_is_stopped_are_refused`, `meal_planner/tests/test_tracker.py::test_no_model_or_open_food_facts_for_a_product_that_could_not_be_saved`, `meal_planner/tests/test_tracker.py::test_an_id_counts_only_where_it_came_from`, `meal_planner/tests/test_ui.py::test_products_wait_while_the_ernaehrungstagebuch_is_stopped`, `meal_planner/tests/test_ui.py::test_a_product_opened_while_the_ernaehrungstagebuch_was_stopped_is_not_saved_over_another`, `meal_planner/tests/test_link.py::test_not_installed_or_stopped_means_not_available`

### X-LINK-014 — Essensplaner stopped while the tracker is open
**Priority:** P1   **Type:** Negative
**Applies to:** Ernährungstagebuch
**Preconditions:** X-LINK-001; tracker open on Rezepte.
**Steps:**
1. Stop the Essensplaner.
2. Within 60 s open a „Aus dem Essensplaner“ recipe; then after 60 s reload Rezepte.
**Expected:**
- Within the cache window the recipe request fails with HTTP 502 „Der Essensplaner ist gerade nicht erreichbar.“, and the UI shows this message, not „Offline“; after the window the section disappears and Profil no longer shows „Verbunden mit dem Essensplaner“.
- Diary entries already recorded from Essensplaner recipes stay, with their values; their pictures show a placeholder (404).
**Automated:** `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_without_the_essensplaner`, partial: `meal_planner/tests/test_ui.py::test_a_service_error_of_the_add_on_shows_its_message_not_offline` (an add-on 502 in the UI)

### X-LINK-015 — Partner restarts with a new IP
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** X-LINK-001.
**Steps:**
1. Restart the tracker (its internal IP may change; check `ha addons info`).
2. Immediately tap „Gegessen?“ in the Essensplaner; then open Essensplaner recipes in the tracker.
**Expected:**
- At most one failed attempt („Das Ernährungstagebuch ist gerade nicht erreichbar.“); the next succeeds (a failed call clears the cache; an unknown caller IP makes the callee ask the Supervisor again).
- The tracker's calls are accepted by the Essensplaner from the new IP.
**Automated:** partial: `meal_planner/tests/test_link.py::test_calls_are_accepted_only_from_the_partners_ip`, `meal_planner/tests/test_link.py::test_a_call_forwards_the_ha_user_and_fails_softly`

### X-LINK-016 — Partner updating during use
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** X-LINK-001.
**Steps:**
1. Start an update of the tracker; during the update use the Essensplaner planner, recipe nutrition and products page.
2. Start an update of the Essensplaner; during it use the tracker's Rezepte and diary.
**Expected:**
- The available app keeps working; the link features degrade as in X-LINK-013/014 (no crash, no 500, recipe nutrition uses the last product list it had).
- After the update the link comes back within ≤ 60 s without restarting the other add-on.
**Automated:** `meal_planner/tests/test_tracker.py::test_the_tracker_products_are_asked_by_one_caller_at_a_time`

### X-LINK-017 — Supervisor not reachable / slow
**Priority:** P3   **Type:** Negative
**Applies to:** both
**Preconditions:** Hard to provoke; restart the Supervisor (`ha supervisor restart`) while using the apps.
**Steps:**
1. During the Supervisor restart open the planner and the tracker's Rezepte.
**Expected:**
- Log `Supervisor not reachable: …`; pages load without link features; no request hangs longer than the 5 s Supervisor timeout; link returns afterwards.
**Automated:** `meal_planner/tests/test_link.py::test_while_one_asks_the_supervisor_the_others_get_the_last_answer`

### X-LINK-018 — One add-on from the store, the other a local copy
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** Essensplaner from the repository, tracker as a local add-on (`local_nutrition_tracker`).
**Steps:**
1. Start both; open the tracker Profil and the planner.
**Expected:**
- They do not find each other (slug prefixes differ): no link features, no errors. With both local (`local_…`) they do find each other.
**Automated:** `meal_planner/tests/test_link.py::test_a_local_copy_finds_its_local_partner`

### X-LINK-019 — Partner answers garbage
**Priority:** P3   **Type:** Negative
**Applies to:** both
**Preconditions:** Dev setup with `NUTRITION_TRACKER_URL`/`MEAL_PLANNER_URL` pointing at a stub server that returns HTML, a non-list, or a product without name.
**Steps:**
1. Open products page / planner recipes.
**Expected:**
- Unusable list items are left out (log `unusable products of the Ernährungstagebuch left out`); a single unusable product/recipe is a German 502: „Das Ernährungstagebuch hat ein unbrauchbares Produkt geschickt.“, „Der Essensplaner hat ein unbrauchbares Rezept geschickt.“, non-JSON → „Das Ernährungstagebuch hat unlesbar geantwortet.“ / „Der Essensplaner hat unerwartet geantwortet.“, shown as such in the UI.
**Automated:** `meal_planner/tests/test_tracker.py::test_broken_products_are_left_out_and_messy_ones_repaired`, `meal_planner/tests/test_tracker.py::test_an_unreadable_answer_is_refused_in_german`, `nutrition_tracker/tests/test_planner.py::test_odd_answers_of_the_essensplaner_are_german_errors`

### X-LINK-020 — Eaten marks for a week range
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Several meals recorded via „Gegessen?“ last week and this week; one deleted in the tracker diary.
**Steps:**
1. Navigate weeks in the planner.
**Expected:**
- Meals recorded show „Gegessen“; the one deleted in the tracker shows „Gegessen?“ again; future days show no chip.
**Automated:** none (manual only)

### X-LINK-021 — Tracker uninstalled and installed again
**Priority:** P2   **Type:** Integration
**Applies to:** both
**Preconditions:** X-LINK-011 done; an ingredient linked to a product scanned in the tracker.
**Steps:**
1. Uninstall the tracker; wait ≥ 60 s and open Produkte und Nährwerte in the Essensplaner.
2. Add a product and link it to an ingredient; restore an Essensplaner file with products.
3. Install and start the tracker again (empty); wait ≥ 30 s and open Produkte und Nährwerte.
4. In the tracker delete, rename and (in the Essensplaner) unlink a product. Make a backup of Home Assistant, a day later repeat 1 and restore the tracker from it.
5. As 4, with step 2 and a changed kcal value of an own product before restoring.
**Expected:**
- 1 and 2: no notice; everything works with the Essensplaner's own products.
- 3: the own products moved again with their links; no ingredient is linked to an unrelated product of the new tracker; `products_moved` is set again.
- 4: the tracker's products and all links are as before; nothing deleted, renamed or unlinked comes back.
- 5: only the additions, the links of step 2 and the changed value are added.
- Merely stopping the tracker never moves anything again.
**Automated:** partial: `meal_planner/tests/test_tracker.py::test_own_products_move_again_after_the_tracker_was_uninstalled`, `meal_planner/tests/test_tracker.py::test_a_tracker_back_with_its_old_data_stays_as_it_was`, `meal_planner/tests/test_tracker.py::test_what_was_changed_meanwhile_goes_to_a_tracker_with_its_old_data`, `meal_planner/tests/test_tracker.py::test_only_a_clear_not_installed_lets_the_products_move_again` (the real uninstall: manual)
