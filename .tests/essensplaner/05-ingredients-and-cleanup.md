# Ingredients, pantry and cleanup

**Scope:** The ingredients page (`views/ingredients.js`, opened via Sammlungen → ⋮ → „Zutaten und Vorrat“): pantry staples („Habe ich immer da“), the list of all ingredient names, merging and renaming (`recipes.merge_ingredients`, `names.py`), suggestions of probably identical names (`similar.py`); tidying older recipes one at a time in the editor and in bulk (`tidy.py`), possible duplicates (`duplicates.py`), the bulk runs now or through the Message Batches API (`batches.py`, `js/bulk.js`) for tidying and for „Zeiten, Nährwerte und Saison“, and the cleanup routes (`routes/cleanup.py`).

**Preconditions / test data:**
- Essensplaner 0.42.3 in HA on a phone (390 px); a second phone for once-per-phone announcements.
- Recipes using „Knoblauch“ (3 recipes), „Knoblauchzehen“ (2), „Zwiebel“ (4), „Zwiebeln“ (1), „Möhre“ (1), „Karotte“ (2), „Schmelzkäse light“ (1), „Schmelzkäse“ (1), „Paprika“/„Paprikia“ (typo), „Kartoffel“ and „Kartoffelmehl“.
- Pantry: „Salz“, „Olivenöl“. A product linked to „Knoblauchzehen“. A recipe on the shopping list with „Knoblauchzehen“ left off; a plan entry with „Knoblauchzehen“ marked „Liegt im Tiefkühler“.
- At least 5 older recipes not tidied (e.g. restored from an old backup or created before 0.30, `tidied = 0`).
- Two recipes with the same title „Chili sin Carne“ (different punctuation/case), and two with ≥ 4 non-spice ingredients overlapping ≥ 75 %.
- API key set (tidying and facts are Claude actions; batch runs cost half).

---

### MP-ING-001 — Open the ingredients page
**Priority:** P1   **Type:** Functional
**Preconditions:** Test data as above.
**Steps:**
1. Sammlungen → ⋮ → „Zutaten und Vorrat“.
2. Use the back arrow; open it again and use the back gesture.
**Expected:**
- Page „Zutaten“ with „Habe ich immer da“ (chips „Salz“, „Olivenöl“ with ✕), the „Ältere Rezepte aufräumen“ section (when there are any), „Zusammenführen“ explanation, „Vorschläge“, „Alle Zutaten“ with filter „Zutaten filtern …“, each row „<Name> · in N Rezepten“ (or „in 1 Rezept“), sorted alphabetically in German order, case variants listed once with the most used spelling.
- Back arrow and back gesture return to „Sammlungen“ (the nav highlights „Sammlungen“).
**Automated:** `meal_planner/tests/test_api.py::test_ingredients_list_counts_recipes_case_insensitive`; `meal_planner/tests/test_ui.py::test_merge_and_rename_ingredients`

### MP-ING-002 — Empty states
**Priority:** P3   **Type:** Edge case
**Preconditions:** A fresh install without recipes and pantry.
**Steps:**
1. Open the ingredients page.
2. Type into the filter.
**Expected:**
- „Noch nichts. Beim Setzen eines Rezepts auf die Einkaufsliste lassen sich Zutaten als „habe ich immer da“ markieren, z. B. Salz und Öl.“; „Noch keine Rezepte mit Zutaten.“; no tidy section, no suggestions.
**Automated:** `meal_planner/tests/test_api.py::test_ingredients_list_empty`

### MP-ING-003 — Remove a pantry staple
**Priority:** P2   **Type:** Functional
**Preconditions:** „Salz“ in the pantry; a recipe with Salz.
**Steps:**
1. Tap ✕ („Salz entfernen“).
2. Put a recipe with Salz on the shopping list.
**Expected:**
- „Salz“ disappears from „Habe ich immer da“ (no undo toast).
- In the check dialog Salz is now ticked by default and lands on the list; „Vorrat prüfen: …“ no longer names it.
**Automated:** partial: `meal_planner/tests/test_api.py::test_pantry_staples_are_left_off_by_default`

### MP-ING-004 — Merge several ingredients
**Priority:** P1   **Type:** Functional
**Preconditions:** „Knoblauch“ (3), „Knoblauchzehen“ (2) with product link, left-off mark and freezer mark as in the test data.
**Steps:**
1. Filter „knob“; tick both.
2. Tap „2 zusammenführen“.
3. Keep the preselected name → „Zusammenführen“.
4. Check recipes, the shopping list, the plan entry and the product link.
**Expected:**
- Dialog „Zutaten zusammenführen“ listing „Knoblauch, Knoblauchzehen“, „Neuer Name“ preselected with the most used („Knoblauch“).
- Result dialog „„Knoblauch“ in 5 Rezepten angepasst.“ with „OK“; selection and filter cleared.
- All recipes say „Knoblauch“ with the category most used among them; the shopping list shows one row; the left-off mark and the product link move to „Knoblauch“ (if it had no link yet).
**Automated:** `meal_planner/tests/test_api.py::test_merge_renames_in_all_recipes_and_adopts_category`; `meal_planner/tests/test_api.py::test_merge_updates_shopping_list`; `meal_planner/tests/test_integrity.py::test_merging_keeps_what_was_left_off`; `meal_planner/tests/test_ui.py::test_merge_and_rename_ingredients`

### MP-ING-005 — Merge into a different name; variant kept as hint
**Priority:** P2   **Type:** Functional
**Preconditions:** „Schmelzkäse light“, „Schmelzkäse“.
**Steps:**
1. Tick both → „2 zusammenführen“ → „Anderer Name …“ → leave empty → „Zusammenführen“.
2. Type „Schmelzkäse“ → „Zusammenführen“.
**Expected:**
- Step 1: „Bitte einen Namen eingeben.“
- Step 2: both recipes have „Schmelzkäse“; the former „Schmelzkäse light“ keeps „light“ as its Sorte (shown on recipe and shopping list).
**Automated:** `meal_planner/tests/test_ui.py::test_merge_into_a_different_name`; `meal_planner/tests/test_api.py::test_merge_keeps_variant_as_note`

### MP-ING-006 — Rename a single ingredient
**Priority:** P2   **Type:** Functional
**Preconditions:** „Paprikia“ (typo) in one recipe.
**Steps:**
1. Tick only „Paprikia“; the button reads „Umbenennen“.
2. Tap it; change the prefilled name to „Paprika“ → „Umbenennen“.
**Expected:**
- Dialog „Zutat umbenennen“ with the name prefilled; no dropdown.
- „„Paprika“ in 1 Rezept angepasst.“; the list now shows „Paprika · in N Rezepten“.
- No confirmation and no undo (DOCS: „lässt sich nicht rückgängig machen“).
**Automated:** `meal_planner/tests/test_api.py::test_merge_to_new_name_renames`; `meal_planner/tests/test_ui.py::test_merge_and_rename_ingredients`

### MP-ING-007 — Merge validation and unknown names
**Priority:** P3   **Type:** Negative
**Preconditions:** API client.
**Steps:**
1. `POST api/ingredients/merge` with `names: []`.
2. With `names: ["Gibtsnicht"]`, `target: "X"`.
3. With a target of 101 characters or only spaces.
**Expected:**
- 422 „Ungültige Eingabe: Zutaten“; 404 „Zutat nicht gefunden“; 422 „Ungültige Eingabe: Neuer Name“. Nothing changes.
**Automated:** `meal_planner/tests/test_api.py::test_merge_validation_is_german`; `meal_planner/tests/test_api.py::test_merge_unknown_name_is_404`

### MP-ING-008 — Merge into a name that already exists with another case
**Priority:** P3   **Type:** Edge case
**Preconditions:** „zwiebel“ (lowercase) in one recipe, „Zwiebel“ in three, „Zwiebeln“ in one.
**Steps:**
1. Tick „Zwiebeln“ only → „Umbenennen“ → „zwiebel“.
**Expected:**
- One ingredient row „Zwiebel“/„zwiebel“ remains (names compare case-insensitively, also for umlauts/ß like „Strauß“/„Strauss“ in the shopping list); no duplicate rows in recipes or on the list.
**Automated:** `meal_planner/tests/test_integrity.py::test_merging_into_a_name_that_is_already_there_keeps_one`

### MP-ING-009 — Selection with the filter
**Priority:** P3   **Type:** UX
**Preconditions:** Ingredients page.
**Steps:**
1. Filter „zwieb“, tick „Zwiebel“; change the filter to „knob“, tick „Knoblauch“.
2. Clear the filter; tap „Auswahl aufheben“.
3. Filter „xyz“.
**Expected:**
- Ticked rows stay visible even when the filter doesn't match; the action bar reads „2 zusammenführen“; the filter field keeps focus while typing.
- „Auswahl aufheben“ unticks all and hides the bar.
- „Keine Zutat gefunden.“
**Automated:** none (manual only)

### MP-ING-010 — Suggestions: merge and dismiss
**Priority:** P2   **Type:** Functional
**Preconditions:** Test data names.
**Steps:**
1. Read „Vorschläge“.
2. Tap „Zusammenführen“ on „Möhre, Karotte → Karotte“.
3. Tap ✕ („Vorschlag ausblenden“) on another suggestion; reload; open the page on phone 2.
**Expected:**
- Suggestions include „Zwiebel, Zwiebeln“, „Knoblauch, Knoblauchzehen“, „Karotte, Möhre“ (synonym), „Schmelzkäse, Schmelzkäse light“, „Paprika, Paprikia“ (typo, ≥ 6 letters); not „Kartoffel, Kartoffelmehl“. The target is the most used name (shorter on a tie); groups with most recipes first.
- Step 2: the names are ticked and the merge dialog opens with the target preselected.
- Step 3: dismissed suggestion stays hidden on this device after reload, but shows on phone 2.
**Automated:** `meal_planner/tests/test_ui.py::test_ingredient_suggestions`; `meal_planner/tests/test_api.py::test_ingredient_suggestions`; `meal_planner/tests/test_similar.py::test_synonyms`; `meal_planner/tests/test_similar.py::test_different`

### MP-ING-011 — Tidy one recipe in the editor
**Priority:** P1   **Type:** Functional
**Preconditions:** An older recipe with „Knoblauchzehen“, „Schmelzkäse light“, „Zwiebel, gewürfelt“; API key set.
**Steps:**
1. Open it → „Bearbeiten“ → „Aufräumen“ (under the ingredients).
2. Review the rows; tap „Abbrechen“.
3. Repeat „Aufräumen“, then „Speichern“.
4. In a recipe with „Knoblauch“, „Basilikum“ and „Käse“, 2 Stk. each, link „Basilikum“ to a product and mark it „Habe ich immer da“; in the editor remove it → „Aufräumen“ → „Speichern“.
**Expected:**
- Step 1: the note „Claude räumt die Zutaten auf …“ while waiting, then „N Zutaten geändert. Bitte prüfen und speichern.“ (or „1 Zutat …“, or „Die Zutaten entsprechen schon den Regeln.“). Names unified („Knoblauch“), Sorte „light“, Zubereitung „gewürfelt“; amounts and units unchanged.
- Step 2: nothing saved.
- Step 3: saved; the recipe is marked tidied; product links, pantry staples and left-off/freezer marks follow renamed ingredients.
- Step 4: „Käse“ has no product and isn't „Habe ich immer da“; nothing of a removed ingredient goes to another one.
**Automated:** `meal_planner/tests/test_ui.py::test_the_editor_tidies_the_ingredients_for_review`; `meal_planner/tests/test_ui.py::test_a_removed_ingredient_leaves_its_product_behind`; `meal_planner/tests/test_ui.py::test_an_ingredient_renamed_in_two_saves_keeps_its_mark`; `meal_planner/tests/test_cleanup.py::test_only_a_renamed_ingredient_passes_its_product_and_marks_on`; `meal_planner/tests/test_cleanup.py::test_the_editor_gets_a_proposal_with_the_same_amounts`; `meal_planner/tests/test_cleanup.py::test_saving_the_tidied_ingredients_takes_links_and_marks_along`

### MP-ING-012 — Tidy in the editor: negative cases
**Priority:** P2   **Type:** Negative
**Preconditions:** Editor of an existing recipe.
**Steps:**
1. Remove all ingredients → „Aufräumen“.
2. Enter an ingredient amount „abc“ → „Aufräumen“.
3. Invalid API key (or limit used up) → „Aufräumen“.
4. Open the editor of a new recipe („Manuell eingeben“).
**Expected:**
- Step 1: „Noch keine Zutaten zum Aufräumen.“
- Step 2: „Menge bei „…“ ist keine Zahl.“
- Step 3: „Die Zutaten konnten nicht aufgeräumt werden: <deutscher Grund>“ (502) or the limit message (429); the rows stay as they were.
- Step 4: no „Aufräumen“ button.
**Automated:** `meal_planner/tests/test_cleanup.py::test_a_failing_model_is_a_german_error`

### MP-ING-013 — Bulk tidy now
**Priority:** P1   **Type:** Functional
**Preconditions:** 5 older recipes; API key; access to the add-on data folder.
**Steps:**
1. Ingredients page: read the section „Ältere Rezepte aufräumen“ → „Aufräumen“.
2. In „Ältere Rezepte aufräumen“ dialog tap „Jetzt“.
3. Leave the page and come back while it runs; wait for the end.
**Expected:**
- Step 1: „5 Rezepte stammen von früher. …“; dialog text „Die Zutaten von 5 Rezepten aufräumen? Das sind 5 Anfragen an Claude … Vorher wird eine Kopie der Datenbank angelegt.“ with „Abbrechen“, „Jetzt“, „Im Batch“.
- `meal_planner.db.before-tidy.bak` exists in `/data` before changes.
- Progress „Zutaten werden aufgeräumt … N von 5“; at the end the toast „5 Rezepte aufgeräumt, M Zutaten geändert.“ and the list shows the new names; the section disappears.
- The whole run counts as one Claude action.
**Automated:** `meal_planner/tests/test_ui.py::test_older_recipes_are_tidied_from_the_ingredients_page`; `meal_planner/tests/test_cleanup.py::test_all_older_recipes_are_tidied_in_the_background`

### MP-ING-014 — Bulk tidy stops after failures
**Priority:** P2   **Type:** Negative
**Preconditions:** 5 older recipes; invalid API key.
**Steps:**
1. „Aufräumen“ → „Jetzt“.
**Expected:**
- The run stops after 3 failures in a row; toast (15 s) „0 Rezepte aufgeräumt, 0 Zutaten geändert. 3 nicht möglich: Der Anthropic-API-Key wird nicht angenommen. …“; recipes unchanged; the section offers „Aufräumen“ again.
**Automated:** `meal_planner/tests/test_cleanup.py::test_the_bulk_run_stops_after_failures_in_a_row`

### MP-ING-015 — Recipes that need no tidying
**Priority:** P3   **Type:** Edge case
**Preconditions:** Only imported or manually created recipes (all tidied).
**Steps:**
1. Open the ingredients page; via API `POST api/tidy`.
**Expected:**
- No „Ältere Rezepte aufräumen“ section; the POST starts nothing (`missing` 0) and makes no backup copy.
**Automated:** `meal_planner/tests/test_cleanup.py::test_nothing_to_tidy_starts_nothing`; `meal_planner/tests/test_cleanup.py::test_new_recipes_follow_todays_rules_already`

### MP-ING-016 — Bulk tidy through the Batch API
**Priority:** P2   **Type:** Integration
**Preconditions:** Real API key; 3 older recipes; phone 1 and phone 2.
**Steps:**
1. „Aufräumen“ → „Im Batch“.
2. Close the app; wait until the batch ends (minutes, up to 24 h); the add-on checks every 60 s.
3. Open the app on phone 1 (any page), then on phone 2, then again on phone 1.
**Expected:**
- Step 1: notice „Aufräumen: Anfragen werden vorbereitet …“, then „Aufräumen für 3 Rezepte im Batch angefragt (seit HH:MM Uhr). Die Ergebnisse kommen meist nach einigen Minuten.“
- A second start while it waits does nothing.
- Step 3: each phone shows the result toast once („3 Rezepte aufgeräumt, M Zutaten geändert.“); the second opening on phone 1 shows nothing. Results older than 3 days are not shown on a phone opened for the first time.
- KI-Nutzung lists the calls at half price.
**Automated:** `meal_planner/tests/test_batches.py::test_older_recipes_are_tidied_through_a_batch`; `meal_planner/tests/test_batches.py::test_while_a_batch_waits_nothing_starts_twice`

### MP-ING-017 — Recipe edited or deleted while its batch waits
**Priority:** P2   **Type:** Edge case
**Preconditions:** A tidy batch waiting for 3 recipes.
**Steps:**
1. Edit recipe 1's ingredients by hand and save; delete recipe 2.
2. Wait for the batch to end.
**Expected:**
- Recipe 1 stays as edited by hand (counted as „nicht möglich“), recipe 2 is skipped silently, recipe 3 is tidied.
**Automated:** `meal_planner/tests/test_batches.py::test_a_deleted_recipe_is_skipped`

### MP-ING-018 — Batch survives an add-on restart; sending fails
**Priority:** P3   **Type:** Integration
**Preconditions:** Real HA install.
**Steps:**
1. Start a batch („Im Batch“ for tidy or facts); restart the add-on while it waits.
2. Start a batch with no internet (or an invalid key).
**Expected:**
- Step 1: after the restart the waiting notice is still there and the results are stored when the batch ends.
- Step 2: the result toast says „0 … 3 nicht möglich: <deutscher Grund>“; no batch is left waiting.
**Automated:** `meal_planner/tests/test_batches.py::test_a_restart_keeps_waiting_for_the_batch`; `meal_planner/tests/test_batches.py::test_sending_fails_with_a_message`; `meal_planner/tests/test_batches.py::test_an_unreadable_batch_is_asked_again_later`

### MP-ING-019 — Fill times, nutrition and seasons for all recipes
**Priority:** P2   **Type:** Functional
**Preconditions:** 4 recipes without times/nutrition or seasons.
**Steps:**
1. Sammlungen → ⋮ → under „Hinweise“ „4 Rezepte ohne vollständige Zeiten, Nährwerte oder Saison“ → „Ermitteln“.
2. „Jetzt“.
3. Repeat later with „Im Batch“ for new recipes.
4. With exactly one recipe missing values, open the dialog again.
**Expected:**
- Dialog „Zeiten, Nährwerte und Saison ermitteln“ with „Für 4 Rezepte … Das sind bis zu 4 Anfragen an Claude …“.
- Step 4: „Für 1 Rezept … Das ist höchstens eine Anfrage an Claude …“.
- Step 2: the start page shows „Zeiten, Nährwerte und Saison werden ermittelt … N von 4“; at the end the toast „Zeiten, Nährwerte und Saison für 4 Rezepte ermittelt.“ and the cards show the times. Stops after 3 failures in a row. Values typed into the editor meanwhile are kept.
- Step 3: batch notice and once-per-phone result as in MP-ING-016.
**Automated:** `meal_planner/tests/test_ui.py::test_fill_times_and_nutrition_for_all_recipes`; `meal_planner/tests/test_api.py::test_fill_all_missing_facts_in_the_background`; `meal_planner/tests/test_api.py::test_fill_all_stops_after_failures_in_a_row`; `meal_planner/tests/test_ui.py::test_times_and_nutrition_through_the_batch_api`; `meal_planner/tests/test_batches.py::test_values_typed_in_meanwhile_are_kept`

### MP-ING-020 — Possible duplicates: view and keep
**Priority:** P2   **Type:** Functional
**Preconditions:** „Chili sin Carne“ and „chili sin carne!“; a pair with ≥ 75 % of their (≥ 4, non-spice) ingredients shared.
**Steps:**
1. Sammlungen → ⋮ (dot shown) → „2 Rezeptpaare sind vielleicht doppelt“ → „Ansehen“.
2. Tap a recipe in a pair; close it.
3. On the title pair tap „Kein Duplikat“.
4. Reopen ⋮.
**Expected:**
- Dialog „Vielleicht doppelt“ with each pair (older recipe first), reason „gleicher Titel“ or „fast dieselben Zutaten“.
- Tapping opens the recipe (deletion via „Bearbeiten“).
- „Kein Duplikat“ removes the pair for good (all phones); the hint now reads „Ein Rezept ist vielleicht doppelt“. When no pair is left the dialog closes.
- Spices/oils („Gewürze, Öle & Soßen“) don't count; plurals, portion words and synonyms do („Knoblauchzehen“ = „Knoblauch“).
**Automated:** `meal_planner/tests/test_ui.py::test_possible_duplicates_are_shown_and_can_be_kept`; `meal_planner/tests/test_cleanup.py::test_the_same_title_is_a_possible_duplicate`; `meal_planner/tests/test_cleanup.py::test_mostly_the_same_ingredients_is_a_possible_duplicate`; `meal_planner/tests/test_cleanup.py::test_spices_dont_make_recipes_the_same`; `meal_planner/tests/test_cleanup.py::test_a_pair_marked_as_no_duplicate_is_not_shown_again`

### MP-ING-021 — Duplicates: deleting one and API errors
**Priority:** P3   **Type:** Edge case
**Preconditions:** One duplicate pair.
**Steps:**
1. Delete one recipe of the pair; open ⋮.
2. Via API `POST api/recipes/duplicates/ignore` with `a == b`, and with an unknown id.
**Expected:**
- Step 1: the hint is gone; no dot.
- Step 2: 404 „Rezept nicht gefunden“ for both.
**Automated:** partial: `meal_planner/tests/test_cleanup.py::test_a_pair_marked_as_no_duplicate_is_not_shown_again`

### MP-ING-022 — Tidy and facts runs need the daily limit
**Priority:** P3   **Type:** Negative
**Preconditions:** `claude_daily_limit` used up for this user; older recipes to tidy and recipes without times or nutrition.
**Steps:**
1. Start „Aufräumen“ → „Jetzt“.
2. Start „Ermitteln“ → „Jetzt“.
**Expected:**
- Both: the dialog closes and a toast says „Für heute sind die N Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“ (API: 429); no run starts, and the section or hint with the button stays.
- A run already going can be polled/started again without counting.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_a_refused_tidy_start_shows_the_reason` (step 1)

### MP-ING-023 — Merging on two phones at once
**Priority:** P3   **Type:** Edge case
**Preconditions:** Phones A and B on the ingredients page.
**Steps:**
1. On A merge „Zwiebeln“ into „Zwiebel“.
2. On B (stale page) tick „Zwiebeln“ and rename it to „Zwiebel rot“.
**Expected:**
- B gets the toast „Zutat nicht gefunden“ (the name no longer exists); after re-render B shows the merged list. No data loss.
**Automated:** none (manual only)

### MP-ING-024 — Type in the filter while the tidying ends
**Priority:** P3   **Type:** Regression
**Preconditions:** Phone (on-screen keyboard); older recipes to tidy; API key set.
**Steps:**
1. „Aufräumen“ → „Jetzt“, then type in „Zutaten filtern …“ until the toast shows.
2. On a slow connection rename an ingredient in a recipe's editor, „Speichern“, close it at once, open „Zutaten und Vorrat“ (then „Produkte und Nährwerte“) and type in the filter until it is saved.
**Expected:**
- The keyboard stays open, the text and the cursor stay where they are; the list and the suggestions (step 2: „Zutaten ohne Produkt“ too) show the new names at once.
**Automated:** `meal_planner/tests/test_ui.py::test_the_ingredient_filter_keeps_the_focus_when_the_tidying_ends`; `meal_planner/tests/test_ui.py::test_the_pages_with_a_filter_show_a_saved_recipe_while_someone_types`

### MP-ING-025 — Go on typing while „Aufräumen“ runs in the editor
**Priority:** P2   **Type:** Regression
**Preconditions:** API key set; a recipe with four ingredients.
**Steps:**
1. Stift → „Aufräumen“; before the answer change the title, the portions and one amount, remove one ingredient and add another.
2. Repeat, but close the editor before the answer, or open another recipe's editor.
**Expected:**
- Step 1: everything typed stays; the untouched ingredients are tidied, and the line under them names the changed one: „Nicht aufgeräumt, weil inzwischen bearbeitet: …“. „Aufräumen“ can't be tapped again while it runs.
- Step 2: nothing opens; the other editor stays as it is.
**Automated:** `meal_planner/tests/test_ui.py::test_what_is_typed_while_the_editor_tidies_stays`; `meal_planner/tests/test_ui.py::test_an_editor_left_while_it_tidies_stays_left`
