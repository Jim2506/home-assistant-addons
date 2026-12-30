# Verification: Moving a planned meal: tap the day instead of a long dropdown

**Result: passed** (2026-12-30, at `ba76c45`)

What belongs to this feature is `git diff 603d834 HEAD` plus the QA commit `6564738`; the branch also contains feature 0009, verified separately. The merge `603d834` changed nothing in `meal_planner/app`, `DOCS.md` or `.docs` compared with 0009's last commit `a44dd6c`.

## Acceptance criteria

All tests are in `meal_planner/tests/test_ui.py` and pass. Paths under "Code" are relative to `meal_planner/app/static/`. "Checked by hand" means a script of its own against the running app in Edge, with the date fixed to Wed 30.12.2026.

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `test_the_meal_menu_shows_the_days_as_tiles` (3), `test_the_move_tiles_start_with_the_shown_week` (2) | `js/views/planner.js:223-244` (one dialog for all three kinds, the `<select>` is gone), `:234` (`start: state.week`, `selected: p.day`), `js/plan-form.js:20-31`. Checked by hand: all three kinds, light and dark |
| AC-2 | met | `test_one_move_tile_is_chosen_at_a_time`, `test_the_redrawn_tiles_work_like_the_first` | `js/plan-form.js:29` (radio inputs of one name, so single choice and arrow keys come from the browser) |
| AC-3 | met | `test_a_meal_moves_to_the_tapped_day` (5), `test_a_tapped_tile_alone_moves_nothing`, `test_moving_saves_the_other_changes_too` (2), `test_the_text_of_an_entry_without_recipe_is_saved_with_its_day`, `test_moving_a_meal_shows_that_it_works`, `test_move_a_meal_and_take_over_last_week` | `js/views/planner.js:307-319` (`saveMeal`: the checked tile, all fields in one `PUT` through `once()`, toast only when the day changed); a tile only updates the date (`js/plan-form.js:32-36`) |
| AC-4 | met | `test_the_chosen_day_stands_beside_the_question_and_opens_the_calendar`, `test_a_date_from_the_calendar` (6), `test_the_redrawn_tiles_work_like_the_first`, `test_clearing_the_date_changes_nothing`, `test_a_date_can_be_typed` | `js/plan-form.js:21-23` (date beside the question), `:38-43` (`showPicker()`), `:46-56` (cleared or half typed: nothing; outside: redrawn from its Monday). Checked by hand: a real mouse click on the date's text runs `showPicker()` without an error; typing with real keys keeps the focus; after clearing, a click puts the chosen day back; a tile after clearing works |
| AC-5 | met | `test_a_refused_day_keeps_the_dialog_open` (3), `test_api.py::test_leftovers_stay_on_or_after_their_cook_day` | `../plan.py:124-128` (unchanged, the only check); `js/views/planner.js:313-316`: the error leaves `saveMeal` before `closeDialog()`, `once()` frees the button. Checked by hand: toast visible, dialog open with the choice |
| AC-6 | met | `test_the_move_dialog_fits_a_small_phone` | `js/views/planner.js:239` (`.actions.sticky`), `css/app.css:122-127`. Checked by hand at 390 × 667, and also at 320 × 568 and 1200 × 800 |
| AC-7 | met | `test_einplanen_keeps_its_own_tiles`, `test_plan_recipe_from_collection`, `test_meal_prep_from_the_recipe`, `test_plan_entry_without_recipe` | `js/plan-form.js:77` (call unchanged, `multiple`, no `calendar`) |

## Tests since QA

`git diff 6564738 HEAD -- '*/tests/*' shared/tests` has no removed or changed line, only additions: feature 0009's tests (from the merge) and `test_a_date_can_be_typed`, which `implementation.md` names. No test was made weaker.

The one existing test changed by QA (`test_move_a_meal_and_take_over_last_week`: a tile instead of `select_option`) follows from AC-1.

## Runs

```
meal_planner:       pytest -q        897 passed, 1 skipped, 201 deselected in 41.66s
                    pytest -q -m ui  188 tests in 5 parallel parts (Edge): 38 + 38 + 38 + 37 + 37 passed, 0 failed, 113 s
                                     the feature's selection again on its own: 35 passed, 153 deselected in 27.90s
nutrition_tracker:  not run: the change doesn't touch it (git diff 4616df0 HEAD -- shared nutrition_tracker is empty)
root:               ruff check .     All checks passed! (0.17.8, as pinned)
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] `Changelog-Fix(meal_planner)` in `355d5b1`, true and with German UI labels; `version` and `CHANGELOG.md` untouched
- [x] Shared files: none changed
- [x] Migration, `REFERENCES`: not applicable, no schema change
- [x] German UI texts; no new request field or option
- [x] Frontend conventions: theme variables only, `icon('planner')`, `html` tag, `data-act` / `data-change`, `once()`, no `confirm()`. The tiles are redrawn with `insertAdjacentHTML` from an `html` template, whose only outside value is the date field's
- [x] Decision record [0102](../../.docs/decisions/0102-move-a-meal-by-tiles.md) (0101 is taken by feature 0010's branch), linked in `.docs/README.md`, links this folder; `DOCS.md` updated; `architecture.md` and backlog: nothing to change; manual scenarios MP-PLAN-005, -007, -011 updated by QA

## Beyond the criteria

- Nothing was built that the analysis didn't ask for. Everything under "Where it fits" is there: fields first, then the days; „Was gibt es?“ over the full width; one tile function for the three dialogs.
- **Only by hand on a device** (MP-PLAN-007, steps 4 to 6): the native date picker in the Companion app on Android and iPhone, clearing or cancelling it there, and the dialog with the keyboard open. Neither the tests nor this verification could see a native picker.
- **Error line under the buttons:** with a low dialog (measured at 390 × 450, about what is left above an open keyboard, and at 740 × 360) „Bitte eintragen, was es gibt.“ stands below the buttons that stay in view and isn't seen until one scrolls. At 390 × 667 and up it is visible. The other dialogs with such buttons share this, the recipe editor much worse, so it is reported as a bug of its own and not counted against this feature.
- Security: no new route, no change on the server.
