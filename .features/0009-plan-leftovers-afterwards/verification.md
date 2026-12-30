# Verification: Plan a meal's leftovers for another day afterwards

**Result: passed** (2026-12-30, at `9906bee`)

## Acceptance criteria

All tests are in `meal_planner/tests/`; UI tests in `test_ui.py`. Paths under "Code" are relative to `meal_planner/app/`.

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `test_the_menu_of_a_recipe_and_of_leftovers_offers_leftovers` (passes) | `static/js/views/planner.js:236` (only with a `recipe_id`; not tied to `recipe`, which is null for leftover entries) |
| AC-2 | met | `test_the_leftovers_sheet_and_the_back_gesture`, `test_lunch_is_eaten_again_in_the_evening` (pass) | `static/js/plan-form.js:138-155` (`leftoverForm`), `:19-26` (`dayTiles`, radio inputs of one name, 14 days from the entry's day). It replaces the ⋮ dialog in the same `#dlg`, so there is one history entry (`openDialog`, `ui.js`) |
| AC-3 | met | `test_the_day_chosen_first_for_leftovers` (6 cases), `test_the_portions_and_slot_given_first_for_leftovers` (6 cases) (pass) | `plan-form.js:140`, `:149` (day), `:145` (household, else `eats`, at least 1), `:146` (slot) |
| AC-4 | met | `test_leftovers_are_planned_for_the_chosen_day`, `test_lunch_is_eaten_again_in_the_evening`, `test_sundays_leftovers_land_in_the_next_week`, `test_leftovers_of_a_cook_day_removed_meanwhile`, `test_api.py::test_leftovers_planned_afterwards_link_to_the_cook_day_and_buy_nothing` (pass) | `plan-form.js:156-171`, `plan.py:88-92` (one insert, the cook day isn't written), card in `planner.js:89` |
| AC-5 | met | `test_more_leftovers_from_a_leftover_day_link_to_the_cook_day` (passes) | `plan-form.js:152` (`p.leftover_of ?? p.id`), `:143` (`leftover_day` comes from the server, so the cook day needn't be in the week shown) |
| AC-6 | met | `test_leftovers_leave_the_shopping_list_alone_and_undo` (2 cases), the API test above (pass) | `plan.py:88-92` (no list change); `POST api/shopping/recipes/range` skips leftover entries (`shopping.py:227`) |
| AC-7 | met | `test_leftovers_leave_the_shopping_list_alone_and_undo`, `test_sundays_leftovers_land_in_the_next_week` (pass) | `plan-form.js:164-170`, `plan.py:161-168` |
| AC-8 | met | `test_a_dish_that_lasted_is_not_short_today`, `test_js_leftovers_beyond_the_surplus_warn_only_on_a_later_cook_day` (pass) | `planner.js:72` (only a cook day that is today counts with its full servings) |
| AC-9 | met | `test_leftovers_of_a_later_dish_ask_to_cook_more`, the JS table above (pass) | `planner.js:72` (later days still use `eats`), `plan.py:149-158` |

## Tests since QA

Unchanged: `git diff c76241a HEAD -- '*/tests/*' shared/tests` is empty. The tests fail for the right reason without the feature: in a scratch copy of `c76241a`, `-k "leftovers or lunch_is or dish_that_lasted"` gives 24 failed, 1 passed, as the test plan says; at `9906bee` the same selection gives 25 passed.

## Runs

```
meal_planner:       pytest -q        897 passed, 1 skipped, 170 deselected in 55.94s
                    pytest -q -m ui  157 tests in 4 parallel parts (Edge): 40 + 39 + 39 + 39 passed, 0 failed, 110 s
nutrition_tracker:  not run: the change doesn't touch it (git diff 4616df0 HEAD -- shared nutrition_tracker is empty)
root:               ruff check .     All checks passed! (python -m ruff, 0.17.8)
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] `Changelog-Feature(meal_planner)` line in `069e7c4`: one line, English with German labels, and true for what the app does. `version` and `CHANGELOG.md` untouched in both add-ons.
- [x] Shared files: none changed
- [x] Migration step and test, `REFERENCES`: not applicable, the schema doesn't change (`plan.leftover_of` exists)
- [x] German UI texts. No new request fields or options, so no `FIELD_LABELS` or translations. „Portionen“ over 100 is answered with „Ungültige Eingabe: Portionen“, and the sheet stays open.
- [x] Frontend conventions: `html` for all markup (the title goes through it, also as `data-title`), `data-act`, relative URLs, `icon('leftovers')`, saving through `once()`, undo instead of a question, no new CSS and no colours
- [x] Decision record `0100` links the feature folder and is listed in `.docs/README.md`; the number is free on every local branch (0010 has 0101). `architecture.md` (table `plan`, `POST api/plan`) and `DOCS.md` (section „Planer“) are updated. No backlog item. Manual case MP-PLAN-032 added.

## Beyond the criteria

- Nothing in the diff goes beyond the analysis, apart from BUG-086 to BUG-089, which the analysis filed. `leftoverForm` is a function of its own instead of a mode of `planForm`; `implementation.md` says so, and the sheet looks as sketched.
- „Einplanen“ draws its tiles with `dayTiles` too: still checkboxes, several days and Meal Prep work (checked in the browser and by the existing tests).
- Looked at in Edge at 390 x 820 px with a long title: the ⋮ dialog and the sheet fit without scrolling in either direction, and the toast is readable in full. Not checked: a real phone, the Android back gesture, the sensors in HA (MP-PLAN-032).
- Also tried with throwaway browser scripts outside the repository: planning from today's leftover day (no warning, linked to yesterday's cook day), removing the new entry and undoing that (the link stays), no connection while saving (the sheet stays with its values, a second try works), „Vorwoche übernehmen“ (the copied cook day warns, as the analysis says).
- Imprecise sentence, not a failure: decision 0100, "Consequences", says that Meal Prep planned for today with too few portions "no longer shows the chip on today's cook day". It didn't show it before either: the household eats its fill on the cook day first (4 portions for 3 on two days gives 3 and 1, `household.shares`), and the server refuses less. The rule changes the chip only when portions or the household size are changed afterwards. Worth correcting before the merge.
- An empty or invalid „Portionen“ („2,5“, „abc“, „0“) plans the recipe's servings without a word, as in „Einplanen“. The analysis and the test plan leave this open; reported as a bug of the existing form.
- Security: no new route and no changed check. The Essensplaner's plan is shared by the household, so there is no per-person data.
