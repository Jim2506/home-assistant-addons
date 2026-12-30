# Test plan: Plan a meal's leftovers for another day afterwards

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md) and the user's decisions in [request.md](request.md). The tests are in the QA commit named in [request.md](request.md).

**Dates.** The UI tests fix the browser's date (`context.clock.set_fixed_time`) to Wednesday 30.12.2026, whose week runs from Mon 28.12. to Sun 3.1., or to Sunday 3.1.2027. The server only answers for the days it is asked about, so the tests give the same result on any day, and they cover the turn of the year. The API test counts from today and doesn't depend on the weekday.

**What the UI tests rely on.** The sheet is the existing „Einplanen“ form in a leftover mode, as the analysis says, so they use its ids: `#ps` (Portionen), `#pml` (Mahlzeit), `#ph` (hint line), `#pd input` (the day tiles, the value is the ISO date), `.actions` (buttons). The button is found by its text „Reste einplanen“.

## Cases

All UI tests are in `meal_planner/tests/test_ui.py`, section "Leftovers of a planned meal for another day (feature 0009)". "Now": **fails**, or **guard** (passes already, protects behaviour the feature relies on).

| AC | Case | Kind | Test | Now |
|---|---|---|---|---|
| AC-1 | Button in the ⋮ of a recipe entry and of a leftover entry, not of „Pizza bestellen“ (decision 3) | UI | `test_the_menu_of_a_recipe_and_of_leftovers_offers_leftovers` | fails |
| AC-2 | Heading, dish, „Kochtag Mi., 30.12.“, „Reste kommen nicht auf die Einkaufsliste.“, Portionen, Mahlzeit, hint „Reicht für 3.“ / „Reicht für 2 von 3.“, „An welchem Tag?“, 14 tiles from the entry's day („Heute“), always exactly one chosen, no recipe choice, no Meal Prep; one back closes it and stays in the planner, „Abbrechen“ too; nothing planned | UI | `test_the_leftovers_sheet_and_the_back_gesture` | fails |
| AC-3 | Day chosen first: today's meal → tomorrow; yesterday's → today; Monday's → today; a later meal → the day after it; 13 days ago → today (last tile); 14 days ago → the day after it (today isn't among the tiles) | UI | `test_the_day_chosen_first_for_leftovers` (6 cases) | fails |
| AC-3 | Portions: household 3 → 3 (from the cook day and from a leftover day); no household → `eats`: 4, 4 − 1 = 3, a leftover day's 1, and 1 when `eats` is 0. Slot: the opened entry's („Mittag“, none = „Egal“) | UI | `test_the_portions_and_slot_given_first_for_leftovers` (6 cases) | fails |
| AC-4 | Friday, 2 portions, Mittag: one linked entry, card „Mittag · 2 Portionen“, „Reste vom Mi., 30.12.“, no cart chip; the cook day stays „Abend · 4 Portionen · Meal Prep“; a double tap plans once; „+“ still plans an ordinary meal afterwards (decision 2) | UI | `test_leftovers_are_planned_for_the_chosen_day` | fails |
| AC-2, AC-4 | The entry's own day: lunch again in the evening | UI | `test_lunch_is_eaten_again_in_the_evening` | fails |
| AC-4 | Error: the cook day was removed on another phone: „Kochtag für die Reste nicht gefunden“, nothing planned | UI | `test_leftovers_of_a_cook_day_removed_meanwhile` | fails |
| AC-5 | From Monday's leftover entry, cook day on Sunday of the week before: „Kochtag So., 27.12.“, linked to Sunday's entry | UI | `test_more_leftovers_from_a_leftover_day_link_to_the_cook_day` | fails |
| AC-6, AC-7 | Cook day on the list (with 5 servings of its own there) and not on it: the list is identical after planning and after „Rückgängig“; the plan is as before; „Woche auf die Einkaufsliste“ adds nothing („Alle Rezepte der Woche stehen schon auf der Liste.“) or only the cook day („1 Rezept auf die Liste“). Toast „Reste von „Chili“ eingeplant für Donnerstag, 31. Dezember“ | UI | `test_leftovers_leave_the_shopping_list_alone_and_undo` (2 cases) | fails |
| AC-4, AC-7 | Sunday's leftovers land in the week not shown: toast „… eingeplant für Montag, 4. Januar“, undo removes them there | UI | `test_sundays_leftovers_land_in_the_next_week` | fails |
| AC-4, AC-6, AC-7 | The sheet's request to `POST api/plan`: 3 of 3 portions linked, cook day keeps 3 servings (`eats` 0), list unchanged, the range adds 0, `DELETE` restores the plan and the list | API | `meal_planner/tests/test_api.py::test_leftovers_planned_afterwards_link_to_the_cook_day_and_buy_nothing` | guard |
| AC-8 | Household 3, 3 portions cooked today, 3 planned for tomorrow: no warning on either; another dish of 2 today still says „1 Portion fehlt“ | UI | `test_a_dish_that_lasted_is_not_short_today` | fails |
| AC-8, AC-9 | `missingPortions` as a table: cook day today, past and later; 2 for 3 today is short by itself; today's leftover entry with too little; two dishes for one meal; lunch and its leftovers on the same day | JS | `test_js_leftovers_beyond_the_surplus_warn_only_on_a_later_cook_day` | fails |
| AC-9 | Friday's dish, leftovers on Saturday: „3 Portionen fehlen“ on Friday; „3 mehr kochen“ → 6 servings, on the list too, the leftovers stay 3, the warning goes | UI | `test_leftovers_of_a_later_dish_ask_to_cook_more` | fails |
| – | Phone layout and the real back gesture, sensors and „Gegessen?“ in HA | manual | MP-PLAN-032 | – |

Implied cases without a new test:
- **Migration, backup and restore:** no schema change and no new data. `leftover_of` in a backup is covered in `test_api.py`, section "Backup file".
- **Refused links** (a leftover day, another recipe, an entry without recipe, a day before the cook day): `test_a_meal_becomes_the_leftovers_of_a_cook_day_again`, `test_leftovers_stay_on_or_after_their_cook_day`.
- **Sensors:** `test_ha_sensors.py` covers leftover entries, which don't differ by how they were planned.
- **„Vorwoche übernehmen“:** `test_copy_week_keeps_meal_prep`; the warning on the copied cook day is the "later" row of the JS table.
- **Offline, the other add-on, Claude:** not involved.

Not specified, so not tested: what an empty or invalid „Portionen“ does in the sheet. The existing „Einplanen“ form sends none, and the server then takes the recipe's servings.

## Existing tests changed

None.

## Manual checks

`.tests/essensplaner/06-planner.md`, MP-PLAN-032: the ⋮ dialog and the sheet on a 390 px phone, the Android back gesture, the sensors and „Gegessen?“ in a real HA.

## Expected failures before the implementation

`python -m pytest -q -m ui tests/test_ui.py -k "leftovers or lunch_is or dish_that_lasted"`: 24 failed, 1 passed (the existing `test_undoing_the_removal_of_a_cook_day_relinks_its_leftovers`).

```
23 UI cases:  the button „Reste einplanen“ isn't in the ⋮ dialog (locator "#dlg button >> text=Reste einplanen": 0 found)
test_js_leftovers_beyond_the_surplus_warn_only_on_a_later_cook_day:
              today's cook day (3 servings, eats 0) gives {"1": 3} instead of {}, and other rows with a cook day today
```

The 23 UI cases all stop at the missing button. To check the steps after it, they were also run against a throwaway prototype outside the repository: all passed there, and single deliberate mistakes in it made them fail.

Existing tests: 897 passed, 1 skipped (`python -m pytest -q`; 896 before, plus the new guard). UI tests: run (Edge). `ruff check .`: clean.
