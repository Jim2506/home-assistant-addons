# Collections, search and filters

**Scope:** The „Sammlungen“ tab (`views/collections.js`, `app/recipe_collections.py`, `routes/collections.py`): the grid with „Alle Rezepte“, creating, renaming and deleting collections, the protected „Unsortiert“, recipes in several collections (editor „Sammlungen“ chips), the search across all recipes, sorting, „Ab 4 Sternen“ and tag filters inside a collection, the ⋮ menu entry points and hints (only as far as they belong to recipes; backup, products, usage and household are other areas).

**Preconditions / test data:**
- Essensplaner 0.42.3 in HA on a phone (390 px); a second phone for concurrent cases.
- Collections: „Unsortiert“ (2 recipes), „Abends“ (5 recipes, 3 with pictures, tags „schnell“, „vegetarisch“), „Meal Prep“ (1 recipe that is also in „Abends“), „Leer“ (no recipes).
- Ratings: two recipes with 5 stars, one with 4, one with 3, rest unrated. One recipe planned on a past day (cooked yesterday), one cooked 3 weeks ago, others never.

---

### MP-COL-001 — Start page grid
**Priority:** P1   **Type:** Functional
**Preconditions:** Test data as above.
**Steps:**
1. Open the Essensplaner.
**Expected:**
- The app starts on „Sammlungen“: header, ⋮ („Mehr“), search „Rezepte durchsuchen …“, tiles „Alle Rezepte“ (count of all recipes), „Unsortiert“ first, then the others in creation order, and „Sammlung erstellen“; the + button („Rezept hinzufügen“) floats above the navigation.
- Each tile shows up to 3 newest pictures (letter placeholder without) and „N Rezepte“ / „1 Rezept“; a recipe in two collections counts in both.
**Automated:** `meal_planner/tests/test_ui.py::test_app_starts_on_collections`; `meal_planner/tests/test_api.py::test_collections_count_recipes_default_first_then_creation_order`; `meal_planner/tests/test_api.py::test_collection_thumbnails_newest_first_max_three`

### MP-COL-002 — Empty „Unsortiert“ is hidden
**Priority:** P3   **Type:** Edge case
**Preconditions:** Move both „Unsortiert“ recipes elsewhere.
**Steps:**
1. Return to the grid.
2. Open the import dialog's „Sammlung“ dropdown.
**Expected:**
- No „Unsortiert“ tile while it is empty; the dropdown still offers „Unsortiert“.
**Automated:** `meal_planner/tests/test_api.py::test_empty_default_collection_is_hidden`; `meal_planner/tests/test_ui.py::test_collection_dropdowns_offer_all_collections`

### MP-COL-003 — Create a collection
**Priority:** P1   **Type:** Functional
**Preconditions:** Grid open.
**Steps:**
1. „Sammlung erstellen“ → name „Sonntag“ → Enter (keyboard „Fertig“).
**Expected:**
- Dialog „Neue Sammlung“ with focus in „Name der Sammlung“; after saving the new, empty collection opens: „Noch keine Rezepte in dieser Sammlung.“ and the tile exists in the grid with „0 Rezepte“.
**Automated:** `meal_planner/tests/test_ui.py::test_collections_grid_search_rename_delete`; `meal_planner/tests/test_api.py::test_create_empty_collection_and_duplicate`

### MP-COL-004 — Collection name validation and duplicates
**Priority:** P2   **Type:** Negative
**Preconditions:** „Abends“ exists.
**Steps:**
1. „Sammlung erstellen“ → empty name (or only spaces) → „Speichern“.
2. Name „ABENDS“ → „Speichern“.
3. Name „unsortiert“ → „Speichern“.
4. Via API create a name of 101 characters.
**Expected:**
- Step 1: „Bitte einen Namen eingeben.“
- Step 2: „Die Sammlung „Abends“ gibt es schon“ (names compare case-insensitively).
- Step 3: „Die Sammlung „Unsortiert“ gibt es schon“.
- Step 4: 422 „Ungültige Eingabe: Name“.
**Automated:** `meal_planner/tests/test_api.py::test_create_empty_collection_and_duplicate`

### MP-COL-005 — Rename a collection
**Priority:** P1   **Type:** Functional
**Preconditions:** „Abends“ holds 5 recipes, one also in „Meal Prep“; „Woche füllen“ was last used with „Abends“ chosen.
**Steps:**
1. Open „Abends“ → ⋮ („Sammlung bearbeiten“) → „Umbenennen“ → „Abendessen“ → „Speichern“.
2. Rename „Abendessen“ to „abendessen“ (case only).
3. Rename it to „Meal Prep“.
**Expected:**
- Step 1: the collection opens under the new name with all 5 recipes; recipes that are only „also in“ it show the new name in their chips; „Woche füllen“ remembers „Abendessen“.
- Step 2: allowed.
- Step 3: „Die Sammlung „Meal Prep“ gibt es schon“.
**Automated:** `meal_planner/tests/test_api.py::test_rename_collection_moves_recipes`; `meal_planner/tests/test_several_collections.py::test_renaming_a_collection_renames_it_everywhere`

### MP-COL-006 — Delete a collection
**Priority:** P1   **Type:** Functional
**Preconditions:** „Abends“: 4 recipes only there, 1 also in „Meal Prep“.
**Steps:**
1. Open „Abends“ → ⋮ → „Löschen“; read the question; „Abbrechen“.
2. Repeat and confirm „Löschen“.
**Expected:**
- Question „Sammlung „Abends“ löschen? 4 Rezepte werden nach „Unsortiert“ verschoben.“ (for one recipe: „1 Rezept wird …“; no sentence if none moves).
- After deleting: back to the grid, toast „Sammlung gelöscht“ (no undo); 4 recipes in „Unsortiert“; the shared recipe stays in „Meal Prep“ only. No recipe is deleted.
**Automated:** `meal_planner/tests/test_api.py::test_delete_collection_moves_recipes_to_default`; `meal_planner/tests/test_several_collections.py::test_deleting_a_collection_keeps_recipes_in_their_others`

### MP-COL-007 — „Unsortiert“ and „Alle Rezepte“ cannot be edited
**Priority:** P2   **Type:** Negative
**Preconditions:** Grid open.
**Steps:**
1. Open „Unsortiert“; open „Alle Rezepte“.
2. Via API `PUT`/`DELETE api/collections/<id of Unsortiert>`.
**Expected:**
- Neither shows the ⋮ „Sammlung bearbeiten“ button.
- API: 400 „„Unsortiert“ kann nicht geändert werden“; unknown id: 404 „Sammlung nicht gefunden“.
**Automated:** `meal_planner/tests/test_api.py::test_default_collection_is_protected`

### MP-COL-008 — Recipe in several collections
**Priority:** P1   **Type:** Functional
**Preconditions:** Recipe X only in „Abends“.
**Steps:**
1. X → „Bearbeiten“ → under „Sammlungen“ also tick „Meal Prep“ → „Speichern“.
2. Check both collections, the grid counts and X's chips.
3. Editor → untick „Abends“, keep „Meal Prep“ → save.
4. Editor → untick all → save.
**Expected:**
- Step 2: X appears in both; counts +1 in „Meal Prep“; chips show „Abends“ then „Meal Prep“ (the first stays its main collection).
- Step 3: X only in „Meal Prep“ (moved).
- Step 4: X in „Unsortiert“.
**Automated:** `meal_planner/tests/test_ui.py::test_a_recipe_in_several_collections`; `meal_planner/tests/test_several_collections.py::test_a_recipe_can_be_in_more_collections`; `meal_planner/tests/test_several_collections.py::test_editing_keeps_the_others_unless_sent`

### MP-COL-009 — New collection typed in the editor
**Priority:** P2   **Type:** Functional
**Preconditions:** Editor of X open.
**Steps:**
1. Type „Grillen“ into „Neue Sammlung (optional)“ → save.
2. Editor again → type „abends“ (an existing collection, other case) → save.
**Expected:**
- Step 1: collection „Grillen“ is created and X is in it (in addition to the ticked ones).
- Step 2: no new collection; X stays/is in „Abends“ once.
**Automated:** partial: `meal_planner/tests/test_integrity.py::test_a_collection_is_made_once`

### MP-COL-010 — Search across all recipes
**Priority:** P1   **Type:** Functional
**Preconditions:** Recipes with title „Linsensuppe“, tag „schnell“, ingredient „Hähnchenbrust“.
**Steps:**
1. Type „linsen“ in „Rezepte durchsuchen …“.
2. Type „SCHNELL“.
3. Type „hähnchen“.
4. Type „xyz“.
5. Clear the field.
**Expected:**
- Results update while typing; the field keeps focus and the keyboard stays open.
- Matches title, tags and ingredient names, case-insensitive; result cards show the collection name.
- Step 4: „Keine Rezepte gefunden.“
- Step 5: the grid returns.
**Automated:** `meal_planner/tests/test_ui.py::test_collections_grid_search_rename_delete`

### MP-COL-011 — Search edge cases
**Priority:** P3   **Type:** Edge case
**Preconditions:** A recipe „Crème brûlée“; a recipe whose ingredient is „Kirschtomaten“.
**Steps:**
1. Search „crème“, „creme“, „tomaten“, a single space, `<script>`.
**Expected:**
- „crème“ finds it; „creme“ does not (no accent folding — record as observation); „tomaten“ finds „Kirschtomaten“ (substring); a space alone shows the grid; `<script>` is treated as text with „Keine Rezepte gefunden.“
**Automated:** none (manual only)

### MP-COL-012 — Sort a collection, remembered on the device
**Priority:** P2   **Type:** Functional
**Preconditions:** „Abends“ with ratings and cooked days as in the test data.
**Steps:**
1. Open „Abends“; choose each sort option: „Neueste zuerst“, „A–Z“, „Beste zuerst“, „Zuletzt gekocht“, „Lange nicht gekocht“.
2. Reload the app and reopen „Abends“; open „Meal Prep“.
3. Open the app on the second phone.
**Expected:**
- Newest: by creation, newest first. A–Z: German order, case-insensitive (Ä next to A). Beste: rating descending, unrated last, ties newest first.
- „Zuletzt gekocht“/„Lange nicht gekocht“: cards show „gestern gekocht“, „vor 3 Wochen gekocht“, „noch nie gekocht“ instead of servings; never-cooked recipes last in both.
- The choice stays after reload and applies to every collection on this device; the other phone keeps its own.
**Automated:** `meal_planner/tests/test_ui.py::test_sort_and_filter_a_collection`; `meal_planner/tests/test_api.py::test_recipes_carry_last_cooked_day`

### MP-COL-013 — „Ab 4 Sternen“ and tag filter
**Priority:** P2   **Type:** Functional
**Preconditions:** „Abends“ with tags and ratings.
**Steps:**
1. Tap „Ab 4 Sternen“.
2. Tap the tag chip „schnell“; tap it again.
3. Combine both so nothing matches.
4. Open a collection without tags and with one recipe.
**Expected:**
- Step 1: only recipes rated 4–5; chip pressed (`aria-pressed="true"`); remembered after reload.
- Step 2: only recipes with „schnell“ (case-insensitive); second tap removes the filter. Tag chips are ordered by use, most used first.
- Step 3: „Keine Rezepte passen zum Filter.“
- Step 4: no sort/filter bar at all.
- A tag filter that doesn't exist in another collection is ignored there.
**Automated:** `meal_planner/tests/test_ui.py::test_sort_and_filter_a_collection`

### MP-COL-014 — Back from a collection
**Priority:** P2   **Type:** UX
**Preconditions:** Inside „Abends“.
**Steps:**
1. Tap the back arrow („Zurück“).
2. Open „Abends“ again and use the phone's back gesture.
**Expected:**
- Both return to the grid; the back gesture does not leave HA.
**Automated:** `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`

### MP-COL-015 — Collection deleted on another phone
**Priority:** P3   **Type:** Edge case
**Preconditions:** Phone A inside „Sonntag“; phone B on the grid.
**Steps:**
1. On B delete „Sonntag“.
2. On A switch tabs and come back to „Sammlungen“.
3. On A, if still visible, open ⋮ → „Umbenennen“ and save.
**Expected:**
- Step 2: A shows the grid (the open collection no longer exists).
- Step 3: if A still had the stale page: „Sammlung nicht gefunden“.
**Automated:** none (manual only)

### MP-COL-016 — Import banner and hints on the start page
**Priority:** P3   **Type:** UX
**Preconditions:** Recipes missing times/nutrition; a possible duplicate pair.
**Steps:**
1. Open the grid; look at ⋮.
2. Open ⋮; close it.
3. Import a recipe while inside a collection.
**Expected:**
- Step 1: a dot on ⋮ when there are new hints.
- Step 2: under „Hinweise“: „N Rezepte ohne vollständige Zeiten, Nährwerte oder Saison“ with „Ermitteln“, and „Ein Rezept ist vielleicht doppelt“ with „Ansehen“; after closing, the dot is gone until a new hint arrives.
- Step 3: the import banner also shows inside the collection.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_possible_duplicates_are_shown_and_can_be_kept`; `meal_planner/tests/test_ui.py::test_fill_times_and_nutrition_for_all_recipes`

### MP-COL-017 — Many collections and recipes on a phone
**Priority:** P3   **Type:** UX
**Preconditions:** 30 collections with long names (40+ characters), 300 recipes.
**Steps:**
1. Scroll the grid; open a collection with 100 recipes; search.
**Expected:**
- Tiles wrap without horizontal scrolling; long names are cut or wrapped, not overflowing; the + button stays reachable above the navigation; search stays responsive while typing.
**Automated:** none (manual only)

### MP-COL-018 — Keyboard access
**Priority:** P3   **Type:** UX
**Preconditions:** Desktop browser.
**Steps:**
1. Tab to a collection tile and press Enter; Tab to a recipe card and press Enter or Space.
**Expected:**
- Tiles and cards open with Enter/Space (`role="button"`, `tabindex="0"`); the opened dialog is named after its heading.
**Automated:** `meal_planner/tests/test_ui.py::test_cards_open_by_keyboard`; `meal_planner/tests/test_ui.py::test_a_dialog_is_named_after_its_heading_and_starts_there`

### MP-COL-019 — Type while times or a bulk run arrive
**Priority:** P2   **Type:** Regression
**Preconditions:** Phone (on-screen keyboard); API key set; two recipes without times.
**Steps:**
1. Open one, tap „Zeiten und Nährwerte ermitteln“, close it and type in „Rezepte durchsuchen …“ until the times arrive.
2. ⋮ → „Ermitteln“ → „Jetzt“, then type in the search until the toast shows.
3. As step 1, but type in „Artikel hinzufügen …“ of the shopping list.
**Expected:**
- The keyboard stays open, the text and the cursor stay where they are.
- Steps 1 and 2: the recipes found show the new times at once, without a reload.
**Automated:** `meal_planner/tests/test_ui.py::test_the_search_keeps_the_focus_when_the_times_arrive`; `meal_planner/tests/test_ui.py::test_the_search_keeps_the_focus_when_a_bulk_run_ends`; `meal_planner/tests/test_ui.py::test_a_new_item_keeps_the_focus_when_the_times_arrive`
