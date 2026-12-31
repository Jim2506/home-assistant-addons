# Recipes: detail, editor, own recipes

**Scope:** The recipe sheet (`views/recipe.js`): servings scaling, rating, notes, times and nutrition, seasons, tags, the „Original“ link; the recipe editor (`views/recipe-editor.js`, shared `js/recipe-form.js`, `js/photos.js`): new recipes typed in by hand, editing, ingredient rows, automatic categories, suggested tags, seasons, own photo, deleting; the API behind it (`routes/recipes.py`, `routes/imports.py` facts). Planning and the shopping list check dialog are only touched where the recipe sheet opens them (covered in depth by the planner/shopping test files).

**Preconditions / test data:**
- Essensplaner 0.42.3 in HA, opened on a phone (390 px) in the Companion app; a desktop browser for keyboard cases.
- Sample recipes: R1 „Linsensuppe“ (4 servings, 8 ingredients incl. "1/2 TL Salz", 5 steps, picture, times and nutrition from the page); R2 imported without servings („Portionen geschätzt“); R3 without times/nutrition; R4 planned in the planner and on the shopping list.
- API key set for categories, facts and tidying (each counts one Claude action).

---

### MP-REC-001 — Open a recipe from a collection
**Priority:** P1   **Type:** Functional
**Preconditions:** R1 in „Abends“.
**Steps:**
1. Sammlungen → „Abends“ → tap the card of R1.
**Expected:**
- A sheet opens with ✕ („Schließen“) and pencil („Bearbeiten“) on top, picture, title, chips: „4 Portionen“ stepper, collection(s), tags, season (only if not all four), „Original“.
- Stars, times/nutrition block, „Notiz hinzufügen“, „Zutaten“ list, „Zubereitung“ with „Kochmodus“, and sticky buttons „Einkaufsliste“ and „Einplanen“.
- The card shows rating stars, „4 Portionen · 8 Zutaten · <Gesamtzeit>“.
**Automated:** partial: `meal_planner/tests/test_api.py::test_recipe_detail_and_404`; `meal_planner/tests/test_ui.py::test_cards_open_by_keyboard`

### MP-REC-002 — Scale servings in the recipe view
**Priority:** P1   **Type:** Functional
**Preconditions:** R1 open (4 servings, "1/2 TL Salz", "200 g Linsen").
**Steps:**
1. Tap „Mehr Portionen“ (+) twice.
2. Tap „Weniger Portionen“ (−) until it stops.
3. Set 6, then tap „Kochmodus“; close it.
4. Set 6, tap „Einplanen“.
**Expected:**
- Step 1: „6 Portionen“; „300 g Linsen“, Salz „0,8 TL“ (0.75 rounded to one decimal, German comma); g/ml from 1000 on switch to kg/l (e.g. „1,5 l“); only amounts and number redraw.
- Step 2: − is disabled at 1; + disabled at 100.
- Step 3: the cooking mode shows „Zutaten für 6 Portionen“; returning shows 6 again.
- Step 4: the plan form is prefilled with 6 servings.
- Reopening the recipe shows its own servings again (the recipe itself is unchanged).
**Automated:** `meal_planner/tests/test_ui.py::test_scale_servings_in_recipe_view`

### MP-REC-003 — Recipe opened from the planner
**Priority:** P2   **Type:** Functional
**Preconditions:** R4 planned with 3 servings.
**Steps:**
1. In the planner tap R4's card.
**Expected:**
- Amounts scaled to the 3 planned servings; no „Einkaufsliste“/„Einplanen“ buttons (the planner card has them); „Portionen geschätzt“ is not shown here.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_rate_recipe_from_the_planner`

### MP-REC-004 — Rate and unrate
**Priority:** P2   **Type:** Functional
**Preconditions:** R1 unrated.
**Steps:**
1. Tap the 4th star.
2. Close the sheet and check the card.
3. Reopen and tap the 4th star again.
4. Via API `PUT api/recipes/<id>/rating` with `{"rating": 6}` and with an unknown id.
**Expected:**
- Step 1: four filled stars; card shows 4 stars.
- Step 3: rating removed, card without stars.
- Step 4: 422 „Ungültige Eingabe: Bewertung“; 404 „Rezept nicht gefunden“.
- Editing the recipe later keeps the rating.
**Automated:** `meal_planner/tests/test_ui.py::test_rate_recipe_in_detail_and_see_it_on_the_card`; `meal_planner/tests/test_api.py::test_rate_and_unrate_recipe`; `meal_planner/tests/test_api.py::test_rating_out_of_range_is_rejected_in_german`; `meal_planner/tests/test_api.py::test_editing_a_recipe_keeps_its_rating`

### MP-REC-005 — Notes
**Priority:** P2   **Type:** Functional
**Preconditions:** R1 without note.
**Steps:**
1. „Notiz hinzufügen“ → type „Beim nächsten Mal weniger Salz“ → „Speichern“.
2. Tap the note, change it, tap „Abbrechen“.
3. Tap the note, clear the text, „Speichern“.
4. Via API save a note of 2001 characters.
**Expected:**
- Step 1: the note shows above „Zutaten“ and in the cooking mode.
- Step 2: unchanged; back on the recipe sheet with the same servings.
- Step 3: note removed, „Notiz hinzufügen“ again.
- Step 4: 422 „Ungültige Eingabe: Notizen“.
**Automated:** `meal_planner/tests/test_ui.py::test_recipe_notes`; `meal_planner/tests/test_api.py::test_recipe_notes`

### MP-REC-006 — Guessed servings flag
**Priority:** P2   **Type:** Functional
**Preconditions:** R2 (imported without servings).
**Steps:**
1. Open R2.
2. Tap „Portionen geschätzt“.
3. In the editor leave servings at 2 and tap „Speichern“.
**Expected:**
- Step 1: chip „Portionen geschätzt“ (tooltip „Das Rezept nennt keine Portionen; angenommen sind 2. Im Editor prüfen.“).
- Step 2: editor opens; under „Portionen“ the hint „Nicht im Rezept angegeben, bitte prüfen.“
- Step 3: the chip is gone for good.
**Automated:** `meal_planner/tests/test_ui.py::test_guessed_servings_are_flagged_until_checked`; `meal_planner/tests/test_api.py::test_guessed_servings_flag`

### MP-REC-007 — Times and nutrition shown and determined
**Priority:** P2   **Type:** Functional
**Preconditions:** R1 (from page), R3 (none). API key set.
**Steps:**
1. Open R1; read the facts block.
2. Open R3; tap „Zeiten und Nährwerte ermitteln“.
3. On R1 tap the refresh button („Zeiten und Nährwerte neu ermitteln“).
**Expected:**
- Step 1: „<x> Arbeitszeit · <y> gesamt“ and „<kcal> kcal · <g> g Eiweiß · … pro Portion“; values from the source without „geschätzt“; values calculated from ingredients show „Aus den Zutaten berechnet: …“ (e.g. „1 mit eigenem Produkt, 3 geschätzt, ohne Safran“).
- Step 2: button shows „Wird ermittelt …“ (up to 90 s), then the values with „geschätzt“; the card shows the total time; seasons are filled if missing.
- Step 3: values determined again; for a web source the page's recipe data is used; Instagram is not fetched again.
**Automated:** `meal_planner/tests/test_ui.py::test_times_and_nutrition_in_the_recipe`; `meal_planner/tests/test_api.py::test_fill_facts_of_one_recipe_with_the_source_page`; `meal_planner/tests/test_api.py::test_fill_facts_doesnt_fetch_instagram_and_reports_failures`

### MP-REC-008 — Determining facts fails
**Priority:** P3   **Type:** Negative
**Preconditions:** Invalid API key, or daily limit used up.
**Steps:**
1. Tap „Zeiten und Nährwerte ermitteln“.
2. Repeat in airplane mode.
**Expected:**
- Step 1: toast „Zeiten und Nährwerte konnten nicht ermittelt werden: <deutscher Grund>“ (HTTP 502), or the daily-limit message (429); the sheet redraws unchanged.
- Step 2: the button returns to its previous label, enabled, for another try; offline notice.
**Automated:** partial: `meal_planner/tests/test_api.py::test_fill_facts_doesnt_fetch_instagram_and_reports_failures`

### MP-REC-009 — Create a recipe by hand (happy path)
**Priority:** P1   **Type:** Functional
**Preconditions:** Inside collection „Abends“; household set to 3 persons.
**Steps:**
1. „Rezept hinzufügen“ → „Manuell eingeben“.
2. Check the defaults.
3. Title „Omas Pfannkuchen“, servings 4, ingredients: „Mehl“ 250 g, „Milch“ „1,5“ l, „Eier“ „2“ Stk., „Zucker“ „1/2“ EL; steps on three lines (one empty line between); „Speichern“.
**Expected:**
- Step 2: header „Neues Rezept“, servings prefilled with the household size (3; else 2), „Abends“ ticked under „Sammlungen“, no „Löschen“ and no „Aufräumen“ button.
- Step 3: the recipe sheet opens; amounts 1,5 l and 0,5 EL; empty step lines dropped; known ingredients take the category they have elsewhere, new ones get one from Claude on saving (one request for all); recipe counts as tidied (not offered in „Ältere Rezepte aufräumen“).
**Automated:** `meal_planner/tests/test_ui.py::test_manual_recipe_create_edit_and_validation`; `meal_planner/tests/test_api.py::test_create_manual_recipe_normalises_input`; `meal_planner/tests/test_categories.py::test_new_names_are_asked_together_once`

### MP-REC-010 — Editor validation messages
**Priority:** P1   **Type:** Negative
**Preconditions:** Editor open for a new recipe.
**Steps:**
1. Leave the title empty → „Speichern“.
2. Title set; servings „0“ → „Speichern“.
3. Servings „150“ → „Speichern“.
4. Servings 2; ingredient row with amount „2“ but no name → „Speichern“.
5. Ingredient „Salz“ amount „etwas“ → „Speichern“.
6. kcal „viel“ → „Speichern“.
**Expected:**
- Step 1: „Bitte einen Titel eingeben.“
- Step 2: „Portionen müssen mindestens 1 sein.“
- Step 3: server answer „Ungültige Eingabe: Portionen“ (upper limit 100 is only checked by the server).
- Step 4: „Bei einer Zutat fehlt der Name.“
- Step 5: „Menge bei „Salz“ ist keine Zahl.“
- Step 6: „Zeiten und Nährwerte müssen Zahlen sein.“
- Nothing is saved in any step; the editor keeps all typed values.
**Automated:** `meal_planner/tests/test_ui.py::test_manual_recipe_create_edit_and_validation`; `meal_planner/tests/test_api.py::test_recipe_validation_errors_are_german`

### MP-REC-011 — Field limits (long texts, many rows)
**Priority:** P3   **Type:** Edge case
**Preconditions:** API client or editor.
**Steps:**
1. Save a title of 201 characters.
2. Save an ingredient name of 201 characters.
3. Save 201 ingredients / 101 steps.
4. Save 21 tags, or a tag of 41 characters.
5. Save „Quelle“ `javascript:alert(1)` and `ftp://x`.
**Expected:**
- 422 with „Ungültige Eingabe: Titel“, „Ungültige Eingabe: Zutaten 1. Name“, „Ungültige Eingabe: Zutaten“ / „Ungültige Eingabe: Zubereitung“, „Ungültige Eingabe: Schlagwörter“ (… „Schlagwörter 1.“), „Ungültige Eingabe: Quelle“.
- The editor shows the message in red, nothing is saved.
**Automated:** partial: `meal_planner/tests/test_api.py::test_recipe_validation_errors_are_german`

### MP-REC-012 — Unicode and special characters
**Priority:** P3   **Type:** Edge case
**Preconditions:** Editor open.
**Steps:**
1. Title `Crème brûlée „Spezial“ <b>fett</b> 🍮`, ingredient „Äpfel“, step `<img src=x onerror=alert(1)>`.
2. Save, open the recipe, the card, the cooking mode and the search.
**Expected:**
- Text shows literally everywhere (no HTML rendered, no script runs).
- Search „äpfel“ and „ÄPFEL“ both find the recipe.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_js_html_escapes_what_it_puts_in`

### MP-REC-013 — Edit an existing recipe; the shopping list follows
**Priority:** P1   **Type:** Functional
**Preconditions:** R4 is on the shopping list with 4 servings; one ingredient left off in the check dialog.
**Steps:**
1. Open R4 → „Bearbeiten“ → change an amount, rename the left-off ingredient in place (same amount and unit), add an ingredient → „Speichern“.
2. Open „Einkaufsliste“.
**Expected:**
- Header „Rezept bearbeiten“; saving returns to the recipe sheet.
- The list is rebuilt: new amount and new ingredient appear; the renamed ingredient stays left off; checked items stay checked unless more is needed.
- Picture, rating and notes unchanged.
**Automated:** `meal_planner/tests/test_api.py::test_update_recipe_rebuilds_shopping_list`; `meal_planner/tests/test_cleanup.py::test_a_rename_by_hand_keeps_what_is_left_off_and_thawed`; `meal_planner/tests/test_api.py::test_update_keeps_thumbnail`

### MP-REC-014 — Ingredient rows: add, remove, details
**Priority:** P2   **Type:** Functional
**Preconditions:** Editor open for R1.
**Steps:**
1. „Zutat“ → a new empty row appears and its name field has focus.
2. Remove a row with its remove button.
3. Open „Sorte, Zubereitung, Kategorie“ of „Frischkäse“: Sorte „light“, Zubereitung „zimmerwarm“, Kategorie „Milch, Käse & Eier“.
4. Type a new name „Zitronengras“ with category „Kategorie automatisch“.
5. Save and check recipe and shopping list.
**Expected:**
- The line under each name shows the category (or „Kategorie beim Speichern“ for new names), the product and „Sorte, Zubereitung“.
- Opened details stay open when another row is added.
- Recipe shows „Frischkäse light, zimmerwarm“; the shopping list shows „light“ but not „zimmerwarm“.
**Automated:** `meal_planner/tests/test_ui.py::test_tags_and_preparation_hints`; `meal_planner/tests/test_api.py::test_preparation_hint_is_stored_but_not_on_the_list`; `meal_planner/tests/test_ui.py::test_the_editor_finds_categories_and_adds_scanned_products`

### MP-REC-015 — Categories without API key / limit reached
**Priority:** P3   **Type:** Negative
**Preconditions:** No API key (or daily limit used up).
**Steps:**
1. Create a recipe with a new ingredient name and „Kategorie automatisch“.
**Expected:**
- Saving works; the new name gets „Sonstiges“; known names take their known category. No error is shown.
**Automated:** `meal_planner/tests/test_categories.py::test_without_an_answer_the_names_stay_sonstiges`; `meal_planner/tests/test_categories.py::test_the_request_counts_against_the_persons_limit`

### MP-REC-016 — Scan an ingredient in the editor
**Priority:** P2   **Type:** Integration
**Preconditions:** Phone with camera, HA over https; a product with barcode.
**Steps:**
1. Editor → „Scannen“ → scan the barcode → save the product.
2. Check the new row.
3. Cancel a second scan.
**Expected:**
- A row with the product's name, unit „g“, the amount field focused, the product shown under the name; empty rows are dropped.
- The product is linked to that ingredient name (in all recipes).
- Cancelling returns to the editor with everything typed kept.
**Automated:** `meal_planner/tests/test_ui.py::test_the_editor_finds_categories_and_adds_scanned_products`

### MP-REC-017 — Suggested and own tags
**Priority:** P2   **Type:** Functional
**Preconditions:** Editor of a recipe without meat, 25 min total time, 450 kcal, steps mention „Backofen … 200 °C“.
**Steps:**
1. Look at „Schlagwörter“.
2. Tick „vegetarisch“ and „schnell“; type „Sommer-Grillen“ in „Schlagwort hinzufügen“ + Enter; type „VEGETARISCH“ + Enter.
3. Change Koch-/Backzeit so the total is 40 min.
4. Save; filter the collection by tag; search for „grillen“.
**Expected:**
- Step 1: dashed suggestions „vegetarisch“, „vegan“ (if no dairy/honey), „schnell“, „leicht“, „ofen“; not ticked.
- Step 2: „Sommer-Grillen“ added and ticked; the case-variant duplicate is not added.
- Step 3: „schnell“ stays ticked (ticked ones stay), but is no longer suggested elsewhere.
- Step 4: only ticked tags are saved; chips show on the recipe; filter and search find it.
**Automated:** `meal_planner/tests/test_ui.py::test_js_suggested_tags`; `meal_planner/tests/test_api.py::test_tags`

### MP-REC-018 — Seasons in the editor
**Priority:** P2   **Type:** Functional
**Preconditions:** Recipe with seasons „Herbst, Winter“; an old recipe with seasons not determined.
**Steps:**
1. Open the recipe: season chip „Herbst, Winter“.
2. Editor → untick both → save.
3. Old recipe → editor: read the note under „Saison“; save without touching.
**Expected:**
- Step 2: no season chip (whole year); suggestions include it all year.
- Step 3: note starts with „Noch nicht ermittelt.“; saving without touching keeps it "not determined" (filled later by „Ermitteln“).
**Automated:** `meal_planner/tests/test_ui.py::test_the_season_in_the_editor_and_the_recipe`; `meal_planner/tests/test_seasons.py::test_import_and_editor_keep_the_seasons`

### MP-REC-019 — Edit times and nutrition; „geschätzt“ kept only for unchanged values
**Priority:** P3   **Type:** Functional
**Preconditions:** Recipe with estimated values (shows „geschätzt“).
**Steps:**
1. Editor → change only kcal → save.
2. Editor → clear all six fields → save.
**Expected:**
- Step 1: times still „geschätzt“, nutrition no longer marked as estimated.
- Step 2: facts removed; „Zeiten und Nährwerte ermitteln“ appears (unless values are calculated from ingredients).
**Automated:** `meal_planner/tests/test_api.py::test_editor_sets_keeps_and_clears_times_and_nutrition`

### MP-REC-020 — Own photo: add, replace, remove
**Priority:** P2   **Type:** Functional
**Preconditions:** R1 with imported picture; phone camera and gallery.
**Steps:**
1. Editor → „Foto“ → take a photo → „Speichern“.
2. Editor → „Foto“ → choose a large gallery picture (e.g. 12 MP HEIC/JPEG) → „Speichern“.
3. Editor → „Entfernen“ → „Speichern“.
4. Editor → „Foto“ → pick a picture → „Abbrechen“.
5. Editor → „Foto“ → choose a large picture and tap „Speichern“ at once, before its preview shows. Repeat, but tap „Entfernen“ or pick another picture right after the first one.
**Expected:**
- Step 1/2: preview in the editor before saving; after saving the new picture shows on the sheet and card (scaled to max. 1600 px, stored as JPEG; other phones load the new file thanks to `?v=`).
- Step 3: placeholder letter; file deleted.
- Step 4: nothing changes.
- Step 5: „Speichern“ waits for the picture, which is on the recipe that opens. The last action counts. A file that is no picture: „Das Bild lässt sich nicht öffnen.“; the recipe is saved and keeps its photo.
**Automated:** `meal_planner/tests/test_ui.py::test_own_photo_for_a_recipe`; `meal_planner/tests/test_ui.py::test_a_photo_still_scaled_down_at_the_save_counts`; `meal_planner/tests/test_ui.py::test_the_last_photo_picked_or_removed_stays`; `meal_planner/tests/test_api.py::test_photo_upload_replace_and_remove`; `meal_planner/tests/test_api.py::test_editor_save_keeps_own_photo`

### MP-REC-021 — Photo API limits
**Priority:** P2   **Type:** Security
**Preconditions:** API client.
**Steps:**
1. `PUT api/recipes/<id>/photo` with a PNG body.
2. With a 6 MB JPEG; with a chunked body without Content-Length over 5 MB.
3. With an unknown recipe id.
**Expected:**
- 415 „Das Foto muss ein JPEG-Bild sein.“; 413 „Das Foto ist zu groß (höchstens 5 MB).“ (also without Content-Length); 404 „Rezept nicht gefunden“. No file written.
**Automated:** `meal_planner/tests/test_api.py::test_photo_validation`; `meal_planner/tests/test_api.py::test_a_photo_is_cut_off_at_the_limit_without_its_length`

### MP-REC-022 — Photo upload fails after the recipe was saved
**Priority:** P3   **Type:** Edge case
**Preconditions:** New recipe with a photo picked; a way to make the photo upload fail (e.g. throttle network so the 30 s photo timeout is hit, or block `PUT …/photo` in dev tools).
**Steps:**
1. „Speichern“.
2. Tap „Speichern“ again after the error.
**Expected:**
- Step 1: red message „Rezept gespeichert, das Foto aber nicht: <Grund>“; the editor stays open.
- Step 2: the same recipe is updated (no second recipe created).
**Automated:** none (manual only)

### MP-REC-023 — Double tap on „Speichern“
**Priority:** P2   **Type:** Edge case
**Preconditions:** New recipe with new ingredient names (save waits for Claude's categories).
**Steps:**
1. Tap „Speichern“ twice quickly on a slow connection.
2. Repeat, but tap „+ Zutat“ between the two taps.
**Expected:**
- The button is disabled while saving, also after the editor was drawn again; exactly one recipe is created.
**Automated:** `meal_planner/tests/test_ui.py::test_a_new_recipe_is_saved_once_when_the_editor_is_redrawn`; `meal_planner/tests/test_ui.py::test_saving_a_recipe_shows_that_it_works`

### MP-REC-024 — Delete a recipe that is planned and on the list
**Priority:** P1   **Type:** Functional
**Preconditions:** R4 planned and on the shopping list; it has a picture.
**Steps:**
1. Open R4 → „Bearbeiten“ → „Löschen“.
2. In the question tap „Abbrechen“.
3. Repeat and confirm „Löschen“.
**Expected:**
- Question „„<Titel>“ löschen? Es wird auch aus Planer und Einkaufsliste entfernt.“
- Abbrechen: nothing changes.
- Löschen: sheet closes, toast „Rezept gelöscht“ (no undo), recipe gone from collections, planner and shopping list; picture file removed.
**Automated:** `meal_planner/tests/test_ui.py::test_delete_recipe_from_editor`; `meal_planner/tests/test_api.py::test_delete_recipe_cascades`

### MP-REC-025 — Recipe edited or deleted on another phone
**Priority:** P3   **Type:** Edge case
**Preconditions:** Phone A and B both show R1's sheet.
**Steps:**
1. On B delete R1.
2. On A tap a star, or open the editor and save.
**Expected:**
- A gets „Rezept nicht gefunden“ (404) as a toast; no new recipe is created by the save (PUT on a missing id answers 404).
**Automated:** partial: `meal_planner/tests/test_api.py::test_update_unknown_recipe`

### MP-REC-026 — Back gesture closes sheets in order
**Priority:** P2   **Type:** UX
**Preconditions:** Android phone in the Companion app.
**Steps:**
1. Open a recipe → „Bearbeiten“ → back gesture.
2. Open a recipe → „Notiz hinzufügen“ → back gesture.
3. Open a recipe → back gesture.
**Expected:**
- Each back gesture closes exactly the top sheet; no tab change and HA is not left; the editor's unsaved changes are discarded.
**Automated:** `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`

### MP-REC-027 — Phone layout of the sheet and editor
**Priority:** P3   **Type:** UX
**Preconditions:** Phone 390 px, light and dark HA theme.
**Steps:**
1. Open a recipe with a long title, many chips and 30 ingredients; scroll.
2. Open its editor; scroll to the bottom with the keyboard open.
**Expected:**
- ✕ and pencil stay reachable at the top while scrolling; „Einkaufsliste“/„Einplanen“ and „Löschen/Abbrechen/Speichern“ stay sticky at the bottom without a gap; nothing overflows horizontally; colors follow the HA theme.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_sticky_actions_flush_with_the_bottom`; `meal_planner/tests/test_ui.py::test_follows_home_assistant_theme`

### MP-REC-028 — Tap an ingredient to link a product
**Priority:** P3   **Type:** Integration
**Preconditions:** An own product „Exquisa Frischkäse light“ exists.
**Steps:**
1. In the recipe tap „Frischkäse“ → choose the product.
2. Reopen the recipe; tap the ingredient → „Lösen“.
**Expected:**
- The product name shows under the ingredient in this and every recipe with that ingredient; the nutrition basis line counts „1 mit eigenem Produkt“. „Lösen“ removes it.
**Automated:** `meal_planner/tests/test_ui.py::test_recipe_ingredient_uses_an_own_product`

### MP-REC-029 — Close a recipe while it loads
**Priority:** P3   **Type:** Regression
**Preconditions:** Slow connection (dev tools: throttling); recipes R1 and R3.
**Steps:**
1. Open R1, tap a star and close the sheet at once (✕, Escape or the back gesture).
2. Repeat with „Speichern“ in the note, „Speichern“ in the editor and „Fertig“ in the cooking mode.
3. Open R1, tap a star, close the sheet and open R3 at once.
4. Tap the cards of R1 and R3 quickly one after the other.
**Expected:**
- Steps 1 and 2: the sheet stays closed; the rating, the note and the changes are saved.
- Step 3: R3 stays open. Step 4: R3 opens.
**Automated:** `meal_planner/tests/test_ui.py::test_a_recipe_closed_while_it_loads_stays_closed`; `meal_planner/tests/test_ui.py::test_another_recipe_opened_while_one_loads_stays_open`; `meal_planner/tests/test_ui.py::test_of_two_cards_tapped_quickly_the_second_opens`

### MP-REC-030 — Go on typing while a recipe is saved
**Priority:** P2   **Type:** Regression
**Preconditions:** Slow connection, or an ingredient name that is new (Claude sorts it in).
**Steps:**
1. Stift → change the title → „Speichern“; before the recipe opens, change an amount or the title again.
2. Tap „Speichern“ again.
3. Repeat both with a new recipe („Rezept hinzufügen“ → „Manuell eingeben“).
4. „Speichern“ and touch nothing.
**Expected:**
- Step 1: the editor stays open with everything typed, the keyboard and the cursor stay, and above the buttons it says „Gespeichert, aber deine Änderungen seitdem noch nicht. Bitte noch einmal auf „Speichern“ tippen.“
- Step 2: the recipe opens with the last changes. Step 3: only one recipe is created.
- Step 4: the recipe opens as usual.
**Automated:** `meal_planner/tests/test_ui.py::test_what_is_typed_while_a_recipe_is_saved_stays`; `meal_planner/tests/test_ui.py::test_nothing_changed_while_a_recipe_is_saved_opens_it`; `meal_planner/tests/test_ui.py::test_what_is_typed_while_the_saved_recipe_loads_stays`
