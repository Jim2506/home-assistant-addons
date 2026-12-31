# Weekly planner

**Scope:** The Essensplaner's **Planer** tab: week navigation, planning recipes and entries without recipe („Ohne Rezept“) on one or several days, meal slots, moving/editing/removing entries with undo, meal prep with leftover days, household size and default servings, „N Portionen fehlen“, freezer ingredients („Liegt im Tiefkühler“), kcal per day, „Was kochen wir?“, „Was ist da?“, „Woche füllen“, „Anderes Rezept“ and „Vorwoche übernehmen“. Sources: `meal_planner/app/plan.py`, `routes/plan.py`, `ideas.py`, `household.py`, `static/js/views/planner.js`, `plan-form.js`, `household.js`, DOCS.md section „Planer“, decisions 0028, 0035, 0036, 0064, 0066, 0073, 0074, 0078, 0083. Shopping-list effects are only checked here where the planner triggers them; the list itself is in `07-shopping-list.md`.

**Preconditions / test data**
- Add-on running (locally `uvicorn app.main:app --port 8099` or inside HA via the sidebar panel). Phone viewport 390 px (Companion app or browser dev tools) for UX cases.
- At least 10 recipes in 2+ collections (e.g. „Abends“, „Meal Prep“) with servings set (mix of 2 and 4), ratings 1–5 and some unrated, tags („schnell“, „vegetarisch“), categorised ingredients so main ingredients differ (Nudeln, Reis, Hähnchen, Hack, Kartoffeln, Lachs, …) and seasons (one recipe only „Sommer“, one only „Winter“, others all year).
- One recipe with nutrition values (kcal per portion known), one without any values.
- Pantry („Habe ich immer da“) contains „Salz“ and „Olivenöl“.
- Household: not set unless the case says otherwise (Sammlungen → ⋮ → **Haushalt**).
- Note the current date; several cases depend on "today" and on the current week (Monday–Sunday).
- The server's date comes from the add-on container (`TZ` from the Supervisor); the browser uses the phone's local time.

---

### MP-PLAN-001 — Week navigation, labels and calendar jump
**Priority:** P2   **Type:** Functional
**Preconditions:** None.
**Steps:**
1. Open the **Planer** tab.
2. Tap the right arrow („Nächste Woche“) twice, then the left arrow („Vorige Woche“) three times.
3. Tap the week label and pick a date four weeks ahead in the calendar.
4. Tap **Zu dieser Woche**.
**Expected:**
- Label reads „Diese Woche“ for the current week, then „Nächste Woche“, „In 2 Wochen“, „Vorige Woche“ (n = −1), „Vor 2 Wochen“ etc.
- Sub-line shows the range, e.g. „14.–20. Dezember“; across months „29. Dez. – 4. Jan.“.
- Picking any day in the calendar shows the week starting on that day's Monday („In 4 Wochen“).
- **Zu dieser Woche** is shown only when another week is displayed and returns to „Diese Woche“.
- Today's day section is highlighted with „Heute“.
**Automated:** `meal_planner/tests/test_ui.py::test_week_navigation_back_to_this_week`, `meal_planner/tests/test_ui.py::test_js_the_week_in_words_and_names_compared`

### MP-PLAN-002 — Plan a recipe on one day from the planner
**Priority:** P1   **Type:** Functional
**Preconditions:** Recipes exist.
**Steps:**
1. In the current week tap **+** („Essen planen am …“) on tomorrow.
2. Keep „Rezept“, choose a recipe with 4 servings, leave **Portionen** prefilled, **Mahlzeit** „Abend“.
3. Tap **Einplanen**.
**Expected:**
- **Portionen** is prefilled with the recipe's servings (4); changing the recipe in the select updates it to that recipe's servings.
- „An welchen Tagen?“ shows 14 days starting at the tapped day, the tapped day pre-ticked; today is labelled „Heute“.
- After saving the dialog closes, the card shows the title, „Abend · 4 Portionen“ and the cart chip „Einkaufsliste“.
- `GET api/plan?start=<monday>` returns the entry with `servings: 4`, `meal: "Abend"`.
**Automated:** `meal_planner/tests/test_api.py::test_plan_defaults_to_recipe_servings_and_filters_range`, `meal_planner/tests/test_ui.py::test_meal_slot_in_plan_form_and_menu`

### MP-PLAN-003 — Plan from a recipe on several days and jump to the planner
**Priority:** P1   **Type:** Functional
**Preconditions:** A recipe opened from **Sammlungen**.
**Steps:**
1. Tap **Einplanen** in the recipe, tick three days (one of them next week), do not tick **Meal Prep**.
2. Tap **Einplanen**, then **Zum Planer**.
**Expected:**
- The **Meal Prep** row appears only once 2+ days are ticked.
- Confirmation: „Eingeplant an 3 Tagen ab <Wochentag, Tag. Monat>.“ with **OK** / **Zum Planer**.
- **Zum Planer** opens the Planer tab on the week of the first chosen day.
- Each of the three days has its own entry with the full servings (no „Reste vom …“); each can go on the shopping list separately.
**Automated:** `meal_planner/tests/test_api.py::test_plan_several_days`, `meal_planner/tests/test_ui.py::test_plan_recipe_from_collection`

### MP-PLAN-004 — Plan form validation
**Priority:** P2   **Type:** Negative
**Preconditions:** Plan form open from the planner.
**Steps:**
1. Untick all days and tap **Einplanen**.
2. Switch to **Ohne Rezept**, tick a day, leave „Was gibt es?“ empty, tap **Einplanen**.
3. Via API: `POST api/plan` with `{"day":"kein-datum","recipe_id":<id>}`, with `recipe_id: 999`, with `servings: 0`, with `servings: 101`, with 15 entries in `days`, with both `recipe_id` and `title`, and with neither.
4. Back to **Rezept**: enter „2,5“, „abc“, „0“ and „101“ as **Portionen** and tap **Einplanen** each time; then clear the field and tap it again. The same in **Reste einplanen**.
**Expected:**
- 1: „Bitte mindestens einen Tag auswählen.“ under the form; nothing saved.
- 2: „Bitte eintragen, was es gibt.“; nothing saved.
- 3: invalid date / servings 0 / 101 / 15 days → 422 with a German validation message; unknown recipe → 404 „Rezept nicht gefunden“; both or neither of recipe and text → 400 „Rezept oder Text nötig“; empty `days` and no `day` → 400 „Mindestens einen Tag auswählen“.
- 4: „Portionen: eine Zahl von 1 bis 100.“ in the sheet, which stays open; nothing saved. An empty field plans the recipe's servings.
**Automated:** `meal_planner/tests/test_api.py::test_plan_validates_input`, `meal_planner/tests/test_api.py::test_plan_entry_needs_recipe_or_text`, `meal_planner/tests/test_ui.py::test_an_invalid_number_of_portions_is_refused_when_planning`, `meal_planner/tests/test_ui.py::test_an_invalid_number_of_portions_is_refused_for_leftovers`

### MP-PLAN-005 — Entry without recipe („Ohne Rezept“)
**Priority:** P2   **Type:** Functional
**Preconditions:** None.
**Steps:**
1. **+** on a day → **Ohne Rezept** → „Was gibt es?“ = „Essen bei Oma“, Mahlzeit „Mittag“ → **Einplanen**.
2. Tap the card, change the text to „Pizza bestellen“, tap the next day's tile, Mahlzeit „Abend“, **Speichern**.
3. With no recipes at all in the database, open **+** again.
**Expected:**
- The card shows a note icon, the text and „Mittag · Ohne Rezept“; no cart chip, no portions, no kcal contribution (the day's kcal shows „mind. …“ if other meals have values).
- ⋮ menu shows **Was gibt es?** instead of **Portionen**, no freezer picker and no **Anderes Rezept**.
- After saving: text, day and slot are changed; toast „„Essen bei Oma“ verschoben auf <Wochentag, Tag. Monat>“ (old title in the toast).
- Clearing the text and saving shows „Bitte eintragen, was es gibt.“
- Without recipes the form opens directly in **Ohne Rezept** mode with the „Rezept“ segment disabled.
**Automated:** `meal_planner/tests/test_api.py::test_plan_entry_without_recipe`, `meal_planner/tests/test_api.py::test_plan_entry_without_recipe_edit_copy_delete`, `meal_planner/tests/test_ui.py::test_plan_entry_without_recipe`, `meal_planner/tests/test_ui.py::test_plan_entry_without_recipe_when_there_are_no_recipes`, `meal_planner/tests/test_ui.py::test_the_text_of_an_entry_without_recipe_is_saved_with_its_day`

### MP-PLAN-006 — Meal slots order a day
**Priority:** P3   **Type:** Functional
**Preconditions:** One day with four entries planned in this order: „Abend“, no slot („Egal“), „Frühstück“, „Mittag“.
**Steps:**
1. View the day.
2. Open ⋮ of the „Abend“ entry, set Mahlzeit to „Egal“, **Speichern**.
**Expected:**
- Order is Frühstück, Mittag, Abend, then entries without slot (by creation within the same slot).
- After step 2 the entry moves to the end; the API stores `meal: null` (UI sends `""`).
**Automated:** `meal_planner/tests/test_api.py::test_meal_slots_order_a_day`

### MP-PLAN-007 — Move an entry, change servings via ⋮
**Priority:** P1   **Type:** Functional
**Preconditions:** A recipe entry (not meal prep) on Wednesday of the current week, on the shopping list with 4 servings.
**Steps:**
1. ⋮ → **An welchem Tag?**: tap the tile of Friday; **Portionen**: 6; **Speichern**.
2. Open ⋮ again and check the days offered.
3. Enter „abc“, „0“, „2,5“ or „150“ as Portionen and save; then clear the field and save.
4. In the Companion app on Android and on an iPhone: ⋮ → tap the date with the calendar icon beside the question, pick a day three weeks ahead; open it again and clear or cancel it; **Speichern**.
5. The same in a desktop browser with the mouse: click on the date's text, not only on its icon.
6. On a small phone with a recipe of 10 ingredients: scroll the dialog, with light and dark theme; open the keyboard in **Portionen**.
**Expected:**
- Entry is on Friday with „6 Portionen“; toast „„<Titel>“ verschoben auf Freitag, <Tag>. <Monat>“.
- The shopping list keeps its own 4 servings for this recipe (planner and list servings are separate).
- 14 day tiles in two rows, from the Monday of the shown week to the Sunday of the next; exactly one is chosen, today's says „Heute“. The chosen day stands beside the question („Fr., 1.1.“).
- 3: „Portionen: eine Zahl von 1 bis 100.“ above the buttons; the dialog stays open and nothing changes. An empty field leaves the servings unchanged.
- 4, 5: The device's date picker opens on the chosen day. The tiles change to the two weeks from the Monday of the picked day, with that day chosen; clearing or cancelling changes nothing. The entry moves to the picked day.
- 6: **Entfernen**, **Abbrechen** and **Speichern** stay in view and cover no field for good; the chosen tile is readable in both themes.
**Automated:** partial: `meal_planner/tests/test_api.py::test_move_plan_entry`, `meal_planner/tests/test_ui.py::test_move_a_meal_and_take_over_last_week`, `meal_planner/tests/test_ui.py::test_a_meal_moves_to_the_tapped_day`, `meal_planner/tests/test_ui.py::test_a_date_from_the_calendar`, `meal_planner/tests/test_ui.py::test_the_move_dialog_fits_a_small_phone` and the other feature-0008 tests there and `meal_planner/tests/test_ui.py::test_an_invalid_number_of_portions_is_refused_in_the_meal_menu` (the native date picker, keyboard and themes: manual only)

### MP-PLAN-008 — Remove an entry and undo
**Priority:** P1   **Type:** Functional
**Preconditions:** A recipe entry with slot „Abend“, a freezer mark („Hackfleisch“) and on the shopping list.
**Steps:**
1. ⋮ → **Entfernen**.
2. Tap **Rückgängig** in the toast within 5 s.
3. Repeat step 1 and let the toast expire.
**Expected:**
- Entry disappears at once without a question; toast „„<Titel>“ entfernt“ with **Rückgängig**; its recipe is taken off the shopping list.
- Undo re-creates the entry (same day, servings, slot), puts the freezer mark back and puts it back on the shopping list with the portions and the „Zutaten auswählen“ choice it had there, and what was ticked or cleared away for it is so again. What was put on or changed on the list meanwhile stays.
- After the toast expires (5 s) there is no way back.
**Automated:** `meal_planner/tests/test_ui.py::test_remove_planned_meal_and_undo`, `meal_planner/tests/test_ui.py::test_undoing_a_removal_brings_back_the_lists_own_servings_and_choice`, `meal_planner/tests/test_api.py::test_deleting_plan_entry_takes_it_off_the_list`, `meal_planner/tests/test_api.py::test_removing_a_planned_meal_answers_its_list_recipe_for_undo`, `meal_planner/tests/test_api.py::test_undoing_the_removal_of_a_meal_brings_back_its_ticks`, `meal_planner/tests/test_api.py::test_undoing_the_removal_of_a_meal_keeps_ticks_changed_meanwhile`

### MP-PLAN-009 — Meal prep without household
**Priority:** P1   **Type:** Functional
**Preconditions:** Household not set. A recipe with 4 servings.
**Steps:**
1. **Einplanen** → tick Mo, Di, Mi → Portionen 6 → tick **Meal Prep**. Read the hint.
2. **Einplanen**.
3. Repeat with Portionen 2 on Mo, Di, Mi with **Meal Prep**.
**Expected:**
- Hint: „Aufgeteilt: Mo 2 · Di 2 · Mi 2“.
- Mo: card with „6 Portionen · Meal Prep“ and the cart chip; Di and Mi: „2 Portionen“ and chip „Reste vom Mo., <T>.<M>.“ instead of the cart chip.
- Step 3 hint: „Für Mi bleibt nichts übrig. Aufgeteilt: Mo 1 · Di 1 · Mi 0“; saving shows the server error „Für Mittwoch bleibt nichts übrig: mehr Portionen kochen oder weniger Tage wählen.“ and nothing is planned.
**Automated:** `meal_planner/tests/test_api.py::test_meal_prep_cooks_once_and_shops_once`, `meal_planner/tests/test_household.py::test_meal_prep_shares_out_what_is_cooked`, `meal_planner/tests/test_ui.py::test_meal_prep_from_the_recipe`

### MP-PLAN-010 — Meal prep with household and „Für alle Tage: N kochen“
**Priority:** P1   **Type:** Functional
**Preconditions:** Haushalt = 3 Personen. Recipe with 4 servings.
**Steps:**
1. **Einplanen** → tick Mo and Di → Portionen 4 → **Meal Prep**.
2. Tap the chip **Für alle Tage: 6 kochen**.
3. Change Portionen to 8, read the hint, then **Einplanen**.
**Expected:**
- Step 1 hint: „Pro Tag: Mo 3 · Di 1 · es fehlen 2 Portionen“ plus chip **Für alle Tage: 6 kochen** (matches DOCS example).
- Step 2 sets Portionen to 6, hint „Pro Tag: Mo 3 · Di 3“.
- Step 3 hint „Pro Tag: Mo 3 · Di 3 · 2 Portionen bleiben übrig“; saved: Mo 8 servings (eats 5 = 8 − 3), Di leftover with 3 servings.
**Automated:** `meal_planner/tests/test_household.py::test_meal_prep_leaves_what_the_household_doesnt_eat`, `meal_planner/tests/test_ui.py::test_js_portions_for_the_household`

### MP-PLAN-011 — Leftover and cook-day ordering rules
**Priority:** P2   **Type:** Negative
**Preconditions:** Meal prep: cook day Tuesday, leftovers Wednesday and Thursday.
**Steps:**
1. ⋮ on Wednesday (leftover) → tile Monday → **Speichern**; then **Abbrechen**.
2. ⋮ on Tuesday (cook day) → tile Friday → **Speichern**; then **Abbrechen**.
3. ⋮ on Tuesday → tile Wednesday → **Speichern**.
4. ⋮ on Thursday → tile Saturday → **Speichern**.
**Expected:**
- 1: 409 toast „Reste können nicht vor ihrem Kochtag liegen.“; the dialog stays open with Monday chosen, the entry stays on Wednesday.
- 2: 409 toast „Der Kochtag kann nicht nach seinen Resten liegen. Zuerst die Reste-Tage verschieben.“; the dialog stays open.
- 3: allowed (same day as the earliest leftover is not "after").
- 4: allowed; chip still „Reste vom Di., …“.
- Leftover cards have no cart chip and no **Anderes Rezept** / freezer picker in ⋮; their header shows „Reste vom …“.
**Automated:** `meal_planner/tests/test_api.py::test_leftovers_stay_on_or_after_their_cook_day`, `meal_planner/tests/test_ui.py::test_a_refused_day_keeps_the_dialog_open`

### MP-PLAN-012 — Deleting a meal-prep cook day, and undoing it
**Priority:** P2   **Type:** Edge case
**Preconditions:** Meal prep cook day Monday (6 servings, on the shopping list), leftovers Tuesday and Wednesday.
**Steps:**
1. ⋮ on Monday → **Entfernen**.
2. Check Tuesday and Wednesday.
3. Tap **Rückgängig**.
4. Tap **Woche auf die Einkaufsliste**.
**Expected:**
- After 1: Tuesday/Wednesday become ordinary meals (no „Reste vom …“, cart chip shown) with their 2 servings each; Monday's recipe leaves the shopping list.
- After 3: Monday is back with „6 Portionen · Meal Prep“ and back on the list; Tuesday/Wednesday show „Reste vom Mo…“ again, without a cart chip.
- Step 4 adds nothing for Tuesday and Wednesday. With no other meals in the week: „Alle Rezepte der Woche stehen schon auf der Liste.“
**Automated:** `meal_planner/tests/test_api.py::test_deleting_the_cook_day_turns_leftovers_into_meals`, `meal_planner/tests/test_api.py::test_a_meal_becomes_the_leftovers_of_a_cook_day_again`, `meal_planner/tests/test_ui.py::test_undoing_the_removal_of_a_cook_day_relinks_its_leftovers`

### MP-PLAN-013 — Household size setting
**Priority:** P2   **Type:** Functional
**Preconditions:** None.
**Steps:**
1. Sammlungen → ⋮ → **Haushalt**: enter „3“ → **Speichern**.
2. Reopen, enter „0“, „21“, „2,5“, „abc“ → **Speichern** each time.
3. Clear the field → **Speichern**.
4. Plan a recipe with 4 servings and read the hint; then one with 2 servings.
**Expected:**
- 1: toast „Haushalt: 3 Personen pro Mahlzeit.“; menu row shows „3 Personen“.
- 2: „Personen: eine Zahl von 1 bis 20.“; nothing stored (API: 0/21 → 422).
- 3: toast „Haushalt nicht mehr angegeben.“; menu shows „nicht angegeben“.
- 4 (household 3): „3 essen mit · 1 Portion bleibt übrig“; with 2 servings „Reicht für 2 von 3.“; with 3 „Reicht für 3.“ Servings stay the recipe's own (household does not scale them).
**Automated:** `meal_planner/tests/test_household.py::test_the_household_size_is_stored_and_checked`, `meal_planner/tests/test_household.py::test_planning_and_the_list_take_the_recipes_servings`

### MP-PLAN-014 — „N Portionen fehlen“ and its actions
**Priority:** P2   **Type:** Functional
**Preconditions:** Household 4. Tomorrow „Abend“: recipe with 2 servings, on the shopping list. Yesterday: a recipe with 1 serving. Another day „Mittag“: recipe 2 servings + an entry without recipe.
**Steps:**
1. Look at the cards.
2. Tap „2 Portionen fehlen“ on tomorrow → **2 mehr kochen**.
3. Recreate the shortage, tap the chip → **Etwas dazu einplanen**, pick another recipe, save.
4. Meal prep on Sunday and Monday (both ahead) with 5 servings, Sunday on the shopping list: open Monday's week and tap its chip.
**Expected:**
- Chip „2 Portionen fehlen“ on tomorrow's entry only; none on yesterday (past days ignored) and none on the slot that has an entry without recipe; with 3 short of 4 the text is „1 Portion fehlt“.
- Dialog title „2 Portionen fehlen“, text „<Wochentag, Tag. Monat>, Abend: 4 essen mit, „<Titel>“ reicht für 2.“; the first row says „Mehr Portionen an diesem Tag; die Einkaufsliste geht mit“.
- **2 mehr kochen**: entry becomes 4 servings, the list recipe's servings also +2 (list quantities grow), chip disappears.
- **Etwas dazu einplanen**: plan form with the same day and slot preselected and Portionen fixed at 2 (changing the recipe does not reset it).
- On a leftover day the action reads „2 mehr kochen am <Kochtag>“ and adds the servings to both cook day and leftover day. Servings are capped at 100.
- 4: The first row ends with „; die Einkaufsliste geht mit“ although Sunday isn't in the week shown; without Sunday on the list it doesn't.
**Automated:** `meal_planner/tests/test_household.py::test_missing_portions_are_cooked_on_the_cook_day`, `meal_planner/tests/test_ui.py::test_missing_portions_in_the_plan_form_and_the_planner`, `meal_planner/tests/test_ui.py::test_missing_portions_say_the_list_follows_a_cook_day_in_the_week_before`

### MP-PLAN-015 — Freezer ingredients („Liegt im Tiefkühler“)
**Priority:** P2   **Type:** Functional
**Preconditions:** Recipe with „Hackfleisch“ (Fleisch & Fisch), „Erbsen“ (Tiefkühl) and „Salz“ (pantry), planned and on the shopping list.
**Steps:**
1. ⋮ → under **Liegt im Tiefkühler** tick „Hackfleisch“ → **Speichern**.
2. Check the card and the shopping list.
3. ⋮ → untick „Hackfleisch“ and also tick/untick „Salz“ → **Speichern**.
**Expected:**
- Picker lists each ingredient once, „Fleisch & Fisch“ and „Tiefkühl“ ingredients first.
- Card shows a snowflake chip „Hackfleisch“; Hackfleisch disappears from the shopping list for this recipe (other recipes still buy it).
- Unmarking puts Hackfleisch back on the list; a pantry staple (Salz) stays off even after unmarking.
- An entry without recipe offers no freezer picker; the API ignores `thaw` for it.
**Automated:** `meal_planner/tests/test_api.py::test_mark_freezer_ingredients_of_a_plan_entry`, `meal_planner/tests/test_api.py::test_freezer_ingredients_stay_off_the_list`, `meal_planner/tests/test_api.py::test_unmarking_keeps_a_pantry_staple_off`, `meal_planner/tests/test_api.py::test_no_freezer_marks_for_entries_without_recipe`, `meal_planner/tests/test_ui.py::test_mark_ingredients_in_the_freezer`

### MP-PLAN-016 — kcal per day
**Priority:** P3   **Type:** Functional
**Preconditions:** A day with two recipes having 512 and 1340 kcal per portion; another day with one of them plus an entry without recipe; a day with only a recipe without values.
**Steps:**
1. View the week.
**Expected:**
- Day 1: „ca. 1.850 kcal“ (sum rounded to tens, German thousands separator), tooltip „Geplant pro Person: eine Portion jeder Mahlzeit“.
- Day 2: „mind. 510 kcal“.
- Day 3 and empty days: no kcal text.
- Servings and meal prep don't change the value (one portion per meal).
**Automated:** `meal_planner/tests/test_ui.py::test_js_planned_kcal_of_a_day_and_the_product_in_the_shared_list`, `meal_planner/tests/test_products.py::test_plan_entries_carry_the_kcal_of_a_portion`

### MP-PLAN-017 — „Was kochen wir?“ ranking, paging and tags
**Priority:** P2   **Type:** Functional
**Preconditions:** ≥ 13 recipes; one 5-star recipe cooked 3 days ago (planned on a past day); one planned this week; one tagged „schnell“.
**Steps:**
1. Tap **Was kochen wir?**.
2. Tap **Andere Vorschläge** repeatedly until it wraps.
3. Tap the tag chip „schnell“, then tap it again.
4. Tap a suggestion.
**Expected:**
- 6 suggestions per page, best rated and longest not cooked first (unrated counts as 3 stars); the recipe cooked within the last 14 days and the one planned in the range are missing; out-of-season recipes are missing.
- Each card shows stars (if rated) and the cooked text.
- **Andere Vorschläge** pages by 6 and starts again at the beginning after the end.
- Tag chip filters (case-insensitive), `aria-pressed="true"`; with no match: „Keine Vorschläge mit „schnell“.“ Tapping again removes the filter.
- With nothing left: „Keine Vorschläge: alle Rezepte sind schon geplant oder gerade erst gekocht worden.“
- Tapping a card opens the plan form with **Zurück** returning to the suggestions.
**Automated:** `meal_planner/tests/test_api.py::test_plan_suggestions`, `meal_planner/tests/test_api.py::test_suggestions_page_and_filter_by_tag`, `meal_planner/tests/test_ui.py::test_other_suggestions_and_tag_filter`

### MP-PLAN-018 — „Was ist da?“ (recipes for what is at home)
**Priority:** P2   **Type:** Functional
**Preconditions:** Recipes with „Kirschtomaten“, „Feta light“, „Karotten“, „Reis“; pantry has „Olivenöl“.
**Steps:**
1. In **Was kochen wir?** type „Zucchini, Feta, Reis“ and press Enter.
2. Search „Tomaten“, then „Möhre“, then „Ei“.
3. Search „Kaviar“.
4. Tap **Alle Vorschläge**.
**Expected:**
- Results ordered by most entered foods used, then fewest missing; at most 12. Each card: „mit Feta, Reis · fehlt: A, B, C und 2 mehr“ or „· alles da“.
- Spices/oils („Gewürze, Öle & Soßen“) and pantry staples are never listed under „fehlt“.
- „Tomaten“ finds „Kirschtomaten“; „Möhre“ finds „Karotten“; „Ei“ finds „Eier“ but not „Brei“ (compound match needs ≥ 4 letters).
- No match: „Kein Rezept mit „Kaviar“.“
- **Alle Vorschläge** returns to the ranking. API: `have` empty → 422, > 500 characters → 422.
**Automated:** `meal_planner/tests/test_ideas.py::test_recipes_for_what_is_at_home`, `meal_planner/tests/test_ideas.py::test_an_entered_food_matches_its_ingredient`

### MP-PLAN-019 — „Woche füllen“ basic flow and undo
**Priority:** P1   **Type:** Functional
**Preconditions:** Current week, today is Wednesday (or note actual day); Thursday already has a recipe; ≥ 7 recipes with different main ingredients.
**Steps:**
1. Tap **Woche füllen** → leave collections, Mahlzeit „Egal“, Portionen empty → **Füllen**.
2. Tap **Rückgängig**.
**Expected:**
- Only days from today to Sunday that have no entry get a recipe (Mon/Tue in the past and Thursday untouched).
- No two new recipes share a main ingredient (e.g. no two pasta dishes, two chicken dishes or two potato dishes), also not with recipes already planned in the week.
- Each new entry has its recipe's servings.
- Toast „4 Gerichte eingeplant“ (or with „· für N Tage passte nichts“) with **Rückgängig**; undo removes exactly the new entries.
**Automated:** `meal_planner/tests/test_ideas.py::test_a_week_is_filled_without_repeating_the_main_ingredient`, `meal_planner/tests/test_household.py::test_week_filling_takes_the_recipes_servings`, `meal_planner/tests/test_ui.py::test_fill_the_week_and_swap_a_day`

### MP-PLAN-020 — „Woche füllen“ with collections, slot and servings
**Priority:** P2   **Type:** Functional
**Preconditions:** Collections „Abends“ and „Meal Prep“ (a recipe also in „Abends“ via „also in“). Every day ahead has a „Abend“ entry but no „Mittag“.
**Steps:**
1. **Woche füllen** → tick „Abends“ → Mahlzeit „Mittag“ → Portionen „3“ → **Füllen**.
2. On a second phone open **Woche füllen**.
3. Open **Woche füllen**, enter Portionen „0“, „101“, „2,5“ → **Füllen**.
4. With the „Mittag“ slots all filled, choose Mahlzeit „Egal“ → **Füllen**.
**Expected:**
- Only recipes from „Abends“ (own or „also in“) are planned, in slot „Mittag“, 3 servings each.
- The button is visible because days ahead have free slots; a day with an entry without slot counts as taken for every slot.
- Phone 2 shows „Abends“ ticked and „Mittag“ preselected (stored on the server, servings not stored).
- 3: „Portionen: eine Zahl von 1 bis 100.“
- 4: toast „Kein Tag ist mehr frei.“ (with a slot chosen: „Kein Tag ist mehr frei für Mittag.“); when free days exist but nothing fits: „Für die freien Tage passt gerade kein Vorschlag.“
- The collection chips appear only when there are 2+ non-empty collections.
**Automated:** `meal_planner/tests/test_ideas.py::test_a_week_is_filled_from_chosen_collections_in_one_slot_for_the_household`, `meal_planner/tests/test_ideas.py::test_fill_choices_are_checked`, `meal_planner/tests/test_ui.py::test_fill_the_week_from_one_collection_for_lunch`

### MP-PLAN-021 — Season rules for suggestions, fill and swap
**Priority:** P2   **Type:** Edge case
**Preconditions:** Recipe A seasons [„Sommer“], recipe B [„Winter“], recipe C no seasons (all year). Test in December (or set the system/container clock).
**Steps:**
1. Open **Was kochen wir?**, **Woche füllen**, **Anderes Rezept** in a December week.
2. Navigate to a week spanning Feb 28 → Mar 1 and fill it.
**Expected:**
- A never appears in December; B and C do.
- Meteorological seasons: Dec–Feb Winter, Mar–May Frühling, Jun–Aug Sommer, Sep–Nov Herbst. In the week crossing into March a winter-only recipe can be filled up to Feb 28/29 but not on Mar 1 or later.
- Suggestions use the season of max(week start, today).
**Automated:** `meal_planner/tests/test_seasons.py::test_suggestions_fill_and_swap_leave_out_what_is_out_of_season`, `meal_planner/tests/test_seasons.py::test_the_season_of_a_day`

### MP-PLAN-022 — „Anderes Rezept“ (swap)
**Priority:** P2   **Type:** Functional
**Preconditions:** A recipe entry that is a meal-prep cook day with one leftover day, on the shopping list, with a freezer mark. A previous „Woche füllen“ chose collection „Abends“.
**Steps:**
1. ⋮ → **Anderes Rezept**. Repeat 3 times.
2. Keep tapping until no suggestion is left.
3. On a slow network: ⋮ → **Anderes Rezept**, then **Abbrechen** at once. Again, but tap ⋮ of the same card right after **Abbrechen**; again, but tap **Reste einplanen** instead of **Abbrechen**, then **Einplanen**.
**Expected:**
- The menu stays open and shows the new recipe title; the leftover day shows the new recipe too; servings and day unchanged, also those (and the slot) chosen in the dialog but not saved yet; the freezer mark is cleared.
- The shopping list now contains the new recipe's ingredients (pantry staples left off) instead of the old ones.
- Each tap offers a recipe not offered before for this entry, not planned in that week, in season, with a main ingredient not yet in the week, from „Abends“.
- When none is left: toast „Kein weiterer Vorschlag für diese Woche.“
- 3: The dialog stays closed; the card shows the new recipe. Opened again, it ends on the new recipe with its freezer chips. **Reste einplanen** changes to the new recipe and plans its leftovers.
- API: swapping a leftover entry or an entry without recipe → 400 „Nur ein geplantes Rezept lässt sich tauschen, keine Reste und keine eigenen Einträge.“
**Automated:** `meal_planner/tests/test_ideas.py::test_swapping_an_entry_takes_the_next_suggestion`, `meal_planner/tests/test_ideas.py::test_a_swap_keeps_the_variety_of_the_week`, `meal_planner/tests/test_ideas.py::test_swapping_keeps_to_the_collections_of_the_last_fill`, `meal_planner/tests/test_ui.py::test_a_meal_sheet_left_during_a_swap_does_not_come_back`, `meal_planner/tests/test_ui.py::test_a_meal_sheet_still_loading_at_a_swap_shows_the_new_recipe`, `meal_planner/tests/test_ui.py::test_the_leftovers_sheet_follows_a_swap`, `meal_planner/tests/test_ui.py::test_another_recipe_keeps_what_was_changed_in_the_sheet`

### MP-PLAN-023 — „Vorwoche übernehmen“
**Priority:** P2   **Type:** Functional
**Preconditions:** Last week: 5 entries incl. a meal prep (cook + leftover), an entry without recipe, a freezer mark and one on the shopping list. This week empty.
**Steps:**
1. Open this week; tap **Vorwoche übernehmen**. Double-tap quickly in a second try (after undo).
2. Tap **Rückgängig**.
**Expected:**
- The chip appears only when the shown week is empty and the week before has entries.
- All 5 entries copied 7 days later with servings, slots, texts; the meal-prep link is kept (copy shows „Reste vom …“ with this week's cook day).
- Freezer marks and shopping-list state are not copied.
- Toast „5 Gerichte aus der Vorwoche übernommen“; double tap creates only one copy; undo deletes the copies.
- API with `source == target` → 400 „Quell- und Zielwoche sind gleich“.
**Automated:** `meal_planner/tests/test_api.py::test_copy_week_keeps_meal_prep`, `meal_planner/tests/test_ui.py::test_move_a_meal_and_take_over_last_week`

### MP-PLAN-024 — Planner actions that put things on the shopping list
**Priority:** P1   **Type:** Integration
**Preconditions:** Current week, today Wednesday; recipes on Mon, Wed, Fri, one meal-prep leftover on Sat, one entry without recipe.
**Steps:**
1. Tap the cart chip **Einkaufsliste** on Friday's meal, untick one ingredient in „Was brauchst du?“ → **Auf die Liste**.
2. Tap the chip again (now **Auf der Liste**), then **Rückgängig**.
3. Tap **Woche auf die Einkaufsliste**.
**Expected:**
- Chip toggles to „Auf der Liste“ (`aria-pressed="true"`); removing shows toast „Von der Einkaufsliste genommen“ with **Rückgängig** that restores it including the unticked choice.
- **Woche auf die Einkaufsliste** switches to the **Einkaufsliste** tab and adds only entries from today on (Wed, Fri cook day; not Mon, not Sat leftover, not the entry without recipe); toast „2 Rezepte auf die Liste“ with **Rückgängig**. A second tap: „Alle Rezepte der Woche stehen schon auf der Liste.“
- For a future week all its days are included; for a past week all its days too.
- The button is hidden in a week with no recipe entries.
**Automated:** `meal_planner/tests/test_ui.py::test_plan_cart_toggle_and_shopping_list`, `meal_planner/tests/test_ui.py::test_week_button_adds_planned_meals`, `meal_planner/tests/test_ui.py::test_week_on_the_list_says_so_and_can_be_undone`, `meal_planner/tests/test_ui.py::test_taking_a_meal_off_the_list_in_the_planner_can_be_undone`, `meal_planner/tests/test_api.py::test_range_adds_only_missing_plan_entries`

### MP-PLAN-025 — Empty week and empty-state hints
**Priority:** P3   **Type:** UX
**Preconditions:** A week with no entries; the week before also empty.
**Steps:**
1. View the week.
**Expected:**
- Text „Für diese Woche ist noch nichts geplant. Mit + an einem Tag ein Rezept oder einen eigenen Eintrag einplanen.“
- No **Vorwoche übernehmen**, no **Woche auf die Einkaufsliste**; **Woche füllen** only if the week has days from today on.
- **Was kochen wir?** always visible.
**Automated:** none (manual only)

### MP-PLAN-026 — Week boundaries, midnight and DST
**Priority:** P2   **Type:** Edge case
**Preconditions:** Phone time zone Europe/Berlin. Test around the last Sunday of March/October (DST) and around midnight Sunday→Monday.
**Steps:**
1. Open the planner on the DST Sunday; plan a recipe on that Sunday and on the Monday after.
2. Leave the app open over Sunday→Monday midnight, then tap an arrow or switch tabs.
3. In the week crossing New Year, check the range label and kcal.
**Expected:**
- Days are never duplicated or skipped across DST (dates computed at noon); entries appear on the chosen day.
- After midnight „Heute“ moves to Monday on the next render; the previously shown week is now labelled „Vorige Woche“ with **Zu dieser Woche** visible.
- Range label across the year: „29. Dez. – 4. Jan.“.
- Server-side features using "today" (suggestions, **Woche füllen**, HA sensors) use the add-on's time zone; with a correct `TZ` they agree with the phone.
**Automated:** none (manual only)

### MP-PLAN-027 — Two phones planning at the same time
**Priority:** P2   **Type:** Edge case
**Preconditions:** Two phones on the planner, same week.
**Steps:**
1. Phone A plans a recipe on Tuesday; phone B, without reloading, opens ⋮ on another entry and saves.
2. Both phones tap **Woche füllen** → **Füllen** at nearly the same time.
3. Phone A deletes an entry; phone B opens ⋮ of the same entry and taps **Speichern**.
**Expected:**
- The planner does not poll: phone B shows A's change only after the next render (tab switch, navigation, save).
- Concurrent fills run in an immediate transaction one after the other: the second sees the days filled by the first, so no day gets two fill entries.
- Saving a deleted entry: toast „Planeintrag nicht gefunden“ (404); no crash.
**Automated:** none (manual only)

### MP-PLAN-028 — Back gesture and accessibility of planner sheets
**Priority:** P2   **Type:** UX
**Preconditions:** Phone with Companion app (Android back gesture) or browser back.
**Steps:**
1. Open ⋮ on a meal, then back gesture.
2. Open **Was kochen wir?** → a suggestion (plan form) → back gesture twice.
3. Use the keyboard: Tab to a suggestion card, press Enter / Space.
**Expected:**
- Each sheet closes with one back gesture and the app does not leave the planner.
- Suggestion cards have `role="button"`, are focusable and open with Enter/Space.
- Icon-only buttons have labels („Essen planen am …“, „<Titel> ändern oder entfernen“, „Vorige Woche“, „Nächste Woche“).
**Automated:** partial: `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`

### MP-PLAN-029 — Phone layout (390 px)
**Priority:** P3   **Type:** UX
**Preconditions:** 390 px viewport, light and dark HA theme; a day with 3 meals, long titles, chips „Reste vom …“, „2 Portionen fehlen“, „Gegessen?“ and a freezer chip.
**Steps:**
1. Scroll through the week; open the plan form with 14 day boxes and the Meal Prep hint.
**Expected:**
- No horizontal scrolling; chips wrap; long titles wrap or ellipsize without covering the ⋮ button.
- Day picker shows all 14 days with weekday and date; the „Für alle Tage: N kochen“ chip fits.
- Colors follow the HA theme (no hard-coded colours), icons visible in dark mode.
**Automated:** partial: `meal_planner/tests/test_screenshots.py` (screenshots, not assertions)

### MP-PLAN-030 — Large ranges and limits via API
**Priority:** P3   **Type:** Negative
**Preconditions:** API access (local run).
**Steps:**
1. `GET api/plan?start=<date>&days=62`, `days=63`, `days=0`.
2. `GET api/plan/suggestions?start=<date>&limit=31`, `days=32`, `offset=-1`.
3. `POST api/plan/fill` with `days: 15`; `POST api/plan/copy` with `days: 32`.
4. `POST api/plan/<id>/more` with `servings: 0`; `PUT api/household` with `persons: 21`.
**Expected:**
- 62 days answered; 63 / 0 → 422.
- Suggestions: `limit` 1–30, `days` 1–31, `offset ≥ 0`; otherwise 422.
- Fill `days` 1–14, copy `days` 1–31; outside → 422 with German messages.
- `more` servings 1–100, household 1–20 (or `null`); outside → 422.
**Automated:** partial: `meal_planner/tests/test_household.py::test_the_household_size_is_stored_and_checked` (other limits: none)

### MP-PLAN-031 — „Woche füllen“ with Reste-Tage (feature 0002)
**Priority:** P1   **Type:** Functional
**Preconditions:** Household 3 (Sammlungen → ⋮ → **Haushalt**). ≥ 7 recipes of 4 servings with different main ingredients, one recipe of 6 servings. Next week empty. For step 5 the Ernährungstagebuch is installed and linked; for step 6 the HA sensors are on. Phone, 390 px.
**Steps:**
1. Planer → **Nächste Woche** → **Woche füllen**: read the sheet text. → **Füllen**.
2. Look at Thursday and at the cook days; scroll the whole week on the phone.
3. Tap **Woche auf die Einkaufsliste**; then **Rückgängig** on the list toast or remove the recipes again.
4. Fill again, then tap **Rückgängig** in the fill toast.
5. On the day of a Reste-Tag (or move one to today): answer **Gegessen?** on a leftover card.
6. With a Reste-Tag today or tomorrow: check the sensors „Heute“ / „Morgen“ in HA.
7. Remove the household size, open **Woche füllen** again.
**Expected:**
- 1: The sheet says „Was ein Rezept mehr ergibt, als 3 Personen essen, kommt als Reste-Tag in den nächsten Tagen dran.“ Toast „6 Gerichte eingeplant · 1 Reste-Tag“ with **Rückgängig** (with the 6-serving recipe ranked first: a direct leftover day after it, plain meal prep).
- 2: Thursday holds three cards with „Reste vom Mo.“, „Reste vom Di.“, „Reste vom Mi.“, 1 Portion each, no cart chip; Mon–Wed say „4 Portionen · Meal Prep“. No „Portion fehlt“ chip. No leftover lies more than 3 days after its cook day. The three Thursday cards fit the phone width, chips wrap.
- 3: Only the cook days are bought, each with its full 4 servings.
- 4: Every new entry is gone, cook days and leftovers; the week looks as before.
- 5: „Gegessen?“ books the leftover portion in the tracker like any meal-prep leftover.
- 6: The sensor lists the leftover meals as leftovers (no thaw hints).
- 7: The sheet says „Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) plant jeder Tag ein ganzes Rezept.“; a fill plans a whole recipe on every free day, no Reste-Tag.
**Automated:** partial: `meal_planner/tests/test_ideas.py::test_the_surplus_of_three_days_becomes_a_leftover_day` and the other feature-0002 tests there, `meal_planner/tests/test_ui.py::test_fill_the_week_with_a_leftover_day_and_undo`, `meal_planner/tests/test_ui.py::test_fill_the_week_without_a_household_says_so` (steps 5, 6 and the phone layout: manual only)

### MP-PLAN-032 — „Reste einplanen“ from a planned meal (feature 0009)
**Priority:** P2   **Type:** Functional
**Preconditions:** Household 3. Today „Abend“: a recipe planned with 3 portions. Tomorrow free. Phone with the Companion app, 390 px. For step 4 the HA sensors are on; for step 5 the Ernährungstagebuch is installed and linked.
**Steps:**
1. Planer → ⋮ on today's meal: look at the whole dialog, scroll to its end.
2. Tap **Reste einplanen**, look at the sheet, then use the back gesture once.
3. Open it again and tap **Einplanen**.
4. Check the sensors „Heute“ / „Morgen“ in HA.
5. On the next day answer **Gegessen?** on the leftover card.
**Expected:**
- 1: **Reste einplanen** stands above **Anderes Rezept** in the same style; **Entfernen**, **Abbrechen** and **Speichern** are reachable; nothing is cut off sideways.
- 2: All 14 day tiles, both fields and the buttons fit the width; tomorrow is chosen. One back gesture closes the sheet, the planner stays open.
- 3: Toast „Reste von „<Titel>“ eingeplant für <Wochentag, Tag. Monat>“ with **Rückgängig**, readable in full. Tomorrow's card says „Reste vom <heute>“, without cart chip. No „Portionen fehlen“ on either day.
- 4: „Morgen“ lists the meal as leftovers, without thaw hints.
- 5: The leftover portion is booked in the tracker like any meal-prep leftover.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_leftovers_are_planned_for_the_chosen_day`, `meal_planner/tests/test_ui.py::test_a_dish_that_lasted_is_not_short_today` and the other feature-0009 tests there, `meal_planner/tests/test_api.py::test_leftovers_planned_afterwards_link_to_the_cook_day_and_buy_nothing` (steps 4, 5 and the phone layout: manual only)
