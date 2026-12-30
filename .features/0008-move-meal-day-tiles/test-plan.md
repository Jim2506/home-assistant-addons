# Test plan: Moving a planned meal: tap the day instead of a long dropdown

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md) and the user's decisions in [request.md](request.md). The tests are in the QA commit named in [request.md](request.md).

**Dates.** The new tests fix the browser's date (`context.clock.set_fixed_time`) to Wednesday 30.12.2026, whose week runs from Mon 28.12. to Sun 3.1. The server only answers for the days it is asked about, so the tests give the same result on any day, and they cover the turn of the year and a clock change.

**What the tests rely on.** Everything is looked up inside the ⋮ dialog (`#dlg`), never by the order of its buttons, so the tests hold with and without feature 0009's „Reste einplanen“.

- `#md`: the tile group (the id the analysis keeps). One `<label>` per tile with an `<input>` whose value is the ISO date. The arrow keys need radio inputs.
- One `input[type=date]` in the dialog: the calendar. It may stand inside or outside `#md`.
- The chosen day („Mi., 30.12.“) is the text of an element of its own.
- As today: `#mp` (Portionen), `#mm` (Mahlzeit), `#mt` (Was gibt es?), `#mz` (freezer marks), `#mme` (error line), `.actions` (buttons).

## Cases

All in `meal_planner/tests/test_ui.py`, after `test_move_a_meal_and_take_over_last_week`; 0009 adds its tests at the end of the file, and the helpers have names of their own (`move_…`, `MOVE_…`). Kind: UI (`-m ui`). "Now": **fails**, or **guard** (passes already, protects behaviour that must stay).

| AC | Case | Test | Now |
|---|---|---|---|
| AC-1 | Recipe entry, leftover entry, entry without recipe: „An welchem Tag?“, only „Mahlzeit“ is a dropdown, 14 tiles from Mon 28.12. („Mo 28.“ … „So 10.“), today's says „Heute“, the meal's day chosen, two rows of seven | `test_the_meal_menu_shows_the_days_as_tiles` (3) | fails |
| AC-1 | Next week shown: its Monday first, no „Heute“. Week before shown: „Heute“ in the second row. The meal is on that week's Sunday | `test_the_move_tiles_start_with_the_shown_week` (2) | fails |
| AC-2, AC-4 | Tapping another tile, the chosen one again, an earlier one, the last one: always exactly one chosen. Arrow keys both ways, over the end of a row. The date beside the question and the calendar's value follow | `test_one_move_tile_is_chosen_at_a_time` | fails |
| AC-3 | „Speichern“ moves: recipe back before today, ahead over New Year, to the last tile (a week not shown); a leftover day; an entry without recipe. Toast „„<Titel>“ verschoben auf Freitag, 1. Januar“; portions, slot, link and the other entries stay | `test_a_meal_moves_to_the_tapped_day` (5) | fails |
| AC-3 | A tapped tile alone saves nothing: „Abbrechen“ and the back gesture drop it. Saving the meal's own day with 5 portions says nothing about moving | `test_a_tapped_tile_alone_moves_nothing` | fails |
| AC-3, AC-4 | Portions 5, „Mittag“ and a freezer mark are saved with the day, by tile and by calendar (redrawing the tiles doesn't reset them) | `test_moving_saves_the_other_changes_too` (2) | fails |
| AC-3 | Error: entry without recipe and without text → „Bitte eintragen, was es gibt.“, the chosen day stays, nothing moves; then text and day are saved together | `test_the_text_of_an_entry_without_recipe_is_saved_with_its_day` | fails |
| AC-3 | „Speichern“ shows that it works and a double tap sends one request (decision 0098, named in the analysis) | `test_moving_a_meal_shows_that_it_works` | fails |
| AC-4 | The chosen day stands on the line of the question, above the tiles; a tap on its text reaches the date field | `test_the_chosen_day_stands_beside_the_question_and_opens_the_calendar` | fails |
| AC-4 | Dates from the calendar: a Wednesday, a Sunday, the day after the last tile, the day before the first, the clock change on 28.3., a day among the tiles (they stay). Tiles from that Monday, date chosen, „Speichern“ moves there | `test_a_date_from_the_calendar` (6) | fails |
| AC-2, AC-4 | The redrawn tiles can be tapped and moved by arrow key; a date in the first two weeks brings those back with „Heute“ | `test_the_redrawn_tiles_work_like_the_first` | fails |
| AC-4 | Clearing the date keeps the tiles and the choice, which „Speichern“ then uses | `test_clearing_the_date_changes_nothing` | fails |
| AC-5 | „Reste können nicht vor ihrem Kochtag liegen.“ and „Der Kochtag kann nicht nach seinen Resten liegen. Zuerst die Reste-Tage verschieben.“ (by tile and by calendar): message visible, dialog open with the choice and the typed portions, plan unchanged; an allowed day, also the same day as the other entry, then saves from the same dialog | `test_a_refused_day_keeps_the_dialog_open` (3) | fails |
| AC-6 | 390 × 667 px, 10 ingredients: tiles inside the width and at least 44 px high, no sideways scrolling; the three buttons in view and not covered at the top, middle and end of the dialog | `test_the_move_dialog_fits_a_small_phone` | fails |
| AC-7 | „Einplanen“ from a day's + and from the recipe: 14 days from the tapped day or today, several can be ticked and unticked, „Meal Prep“ from two days on and planned as such, no calendar | `test_einplanen_keeps_its_own_tiles` | guard |

**Guards that exist already.** AC-5, the server's rule: `test_api.py::test_leftovers_stay_on_or_after_their_cook_day`. AC-7: `test_ui.py::test_plan_recipe_from_collection`, `::test_meal_prep_from_the_recipe`, `::test_plan_entry_without_recipe`. The dialog by keyboard: `::test_cards_open_by_keyboard` (needs the id `md` to stay).

**Not applicable.** Migration, backup, sensors, the link to the Ernährungstagebuch: no data, route or shared file changes. The planner has no offline mode.

## Existing tests changed

- `meal_planner/tests/test_ui.py::test_move_a_meal_and_take_over_last_week` (AC-1, AC-3): taps the tile of Wednesday instead of `select_option("#md", …)`, because the dropdown goes. The rest is unchanged. It fails until the implementation.

## Manual checks

In `.tests/essensplaner/06-planner.md`; MP-PLAN-005, -007 and -011 described the dropdown and now describe the tiles.

- MP-PLAN-007, steps 4 and 5: the device's own date picker opens from the date, on Android, iPhone and with the mouse in a desktop browser, and what clearing or cancelling it does. The tests set the date field's value and don't see the picker.
- MP-PLAN-007, step 6: the dialog with the keyboard open, and the look in light and dark theme.

## Expected failures before the implementation

`python -m pytest -q -m ui tests/test_ui.py` in Edge, 2026-12-30: 29 new cases and the changed test fail because the dialog still has the dropdown; the guard passes.

```
test_move_a_meal_and_take_over_last_week                    no tile "#md input[value='2026-12-30']" to tap
test_the_meal_menu_shows_the_days_as_tiles (3)              no „An welchem Tag?“; the dialog lists „Tag Montag, 21. Dezember …“
test_the_move_tiles_start_with_the_shown_week (2)           0 tiles instead of 14
test_one_move_tile_is_chosen_at_a_time                      no chosen tile
test_a_meal_moves_to_the_tapped_day (5)                     no tile to tap
test_a_tapped_tile_alone_moves_nothing                      no chosen tile
test_moving_saves_the_other_changes_too (2)                 no tile to tap / no date field
test_the_text_of_an_entry_without_recipe_is_saved_with_its_day   no tile to tap
test_moving_a_meal_shows_that_it_works                      no tile to tap
test_the_chosen_day_stands_beside_the_question_and_opens_the_calendar   no „Mi., 30.12.“
test_a_date_from_the_calendar (6)                           0 tiles instead of 14
test_the_redrawn_tiles_work_like_the_first                  no date field
test_clearing_the_date_changes_nothing                      no tile to tap
test_a_refused_day_keeps_the_dialog_open (3)                no tile to tap / no date field
test_the_move_dialog_fits_a_small_phone                     0 tiles instead of 14
```

The tests can be met: against a throwaway implementation outside the repository all of them passed, also with a „Reste einplanen“ button in the dialog (the tests for AC-1 and AC-6). Taking away the sticky buttons, `once()`, the handling of a cleared date or the update of the calendar's value each made the matching test fail.

Existing tests: 896 passed, 1 skipped (`pytest -q`). UI tests: run, 131 passed (130 existing and the guard). Two existing ones failed in that run for other reasons: `test_failed_import_offers_the_dialog_again` (BUG-082; it fails on the untouched base commit too) and `test_fill_the_week_with_a_leftover_day_and_undo` (the toast was gone before the tap; passed alone and on the base commit). `ruff check .`: clean.
