# Verification: „Eintragen“ shows what was entered recently in any meal

**Result: passed** (2026-12-28, at `4c00de0`)

Judged on the feature's own commits (`4591271` QA, `4d92e1f` implementation); the merge of `main` (`2f1daca`, feature 0003 and bug fixes) is outside this check.

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `test_api.py::test_recent_lists_the_other_meals_below_the_slots_own`, `::test_recent_others_leave_out_the_slots_own_and_deleted_entries`, `::test_recent_others_are_at_most_ten_after_leaving_out_the_slots_own`, `test_recipes.py::test_recent_others_list_recipes_with_their_last_amount`, `::test_recent_others_stay_full_when_a_recipe_among_them_is_no_longer_visible`, `test_planner.py::test_an_essensplaner_recipe_of_another_meal_is_in_the_others` (all pass) | `nutrition_tracker/app/routes/favorites.py:78-82` (one "latest entry per item" query, `slot=?` / `slot<>?`, `deleted=0`), `:91-98` (own keys dropped from the rest, filled in chunks up to `OTHERS_SHOWN = 10`, `:18`), `:101` (`entered` built as before through `recent_items`, `searched` unchanged) |
| AC-2 | met | `test_api.py::test_recent_others_are_private_and_without_quick_entries`, `test_recipes.py::test_recent_others_leave_out_recipes_no_longer_visible` (pass) | `favorites.py:79` (`person_id=?`), `:80` (quick entries excluded: needs product, recipe or planner id with basis), `:71` (`visible_recipes`) |
| AC-3 | met | `test_ui.py::test_recently_entered_at_other_meals_in_the_add_dialog` (passes, Edge) | `nutrition_tracker/app/static/js/views/add.js:166-167` (same row with amount and „Noch einmal eintragen“), `:174-176` (order: slot, „andere Mahlzeiten“, „Zuletzt gesucht“), `:177-178` (empty note only when all lists are empty) |
| AC-4 | met | `test_ui.py::test_plus_on_an_item_of_another_meal_enters_it_in_the_dialogs_meal` (passes; slot `evening` checked through the API, undo checked) | `add.js` `enterAgain` (unchanged; `slot: ctx.slot`, toast with „Rückgängig“ → `deleteEntryNow`); rows of both sections register in `recent[key]` through `itemRow(..., {again})` |
| AC-5 | met | `test_ui.py::test_recently_entered_products_when_picking_an_ingredient` (passes) | `add.js:169` (products of both lists, recipes and Essensplaner recipes filtered out), `:173` (`itemRow(p)` without `again`, so no „+“; act `pickProduct` → `chosen` → `ctx.pick`, `add.js:245,273`) |
| AC-6 | met | `test_ui.py::test_other_meals_and_plus_work_offline_from_the_copy`, `::test_an_old_copy_of_the_recent_items_without_others_still_shows` (pass) | `add.js:164` (`others = []` default for an old copy); cache key `recent?slot=…` unchanged, so prefetch and `cached()` serve the new key offline |

## Tests since QA

`git diff 4591271 HEAD -- '*/tests/*' shared/tests` shows, for this feature:

- `nutrition_tracker/tests/test_ui.py::test_other_meals_and_plus_work_offline_from_the_copy`: one step added, clicking „Schließen“ before expecting the status line gone. Reason in `implementation.md` holds: `app.js:33-46` (`redrawSoon`) skips redraws while `#dlg` is open and catches up on `close`; the status line disappearing under an open dialog is not part of AC-6. The assertions that matter (offline queue „1 Änderung warten“, the pending row at Abend, the entry stored at `evening` once online) are all still there. Not weaker.
- `nutrition_tracker/tests/test_recipes.py`: one test added (`test_recent_others_stay_full_when_a_recipe_among_them_is_no_longer_visible`), recorded in `implementation.md`.
- The other test changes in the range (`meal_planner/tests/test_ui.py`, `nutrition_tracker/tests/test_ui.py` BUG-055/BUG-068, `test_frontend.py`) came in with the merge of `main` and belong to feature 0003 and those bug fixes.

## Runs

```
meal_planner:       pytest -q        895 passed, 1 skipped, 137 deselected in 38.73s   (not touched by the feature; run for the merged branch)
                    pytest -q -m ui  not run (no Essensplaner change in this feature)
nutrition_tracker:  pytest -q        452 passed, 114 deselected in 26.20s
                    pytest -q -m ui  108 passed, 458 deselected in 178.88s (installed Edge)
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] Version bump and `CHANGELOG.md` section: Ernährungstagebuch 0.16.0 → 0.17.0 (minor, after 0003 took 0.16.0), section `## 0.17.0` at the top, English with German labels. Essensplaner unchanged by the feature.
- [x] Shared files: none changed by the feature (`favorites.py`, `add.js` are tracker-only).
- [x] Schema: no change, no migration, no new `*_id` column.
- [x] German UI texts („Kürzlich eingetragen · andere Mahlzeiten“, „Kürzlich eingetragen“); no new request fields, no new options.
- [x] Frontend conventions: markup through `html`, `data-act`, existing `icon('plus')`, relative `recent?slot=…`, no CSS change, no `confirm()`/`alert()`.
- [x] Decision 0095 (links the feature folder, amends 0038) listed in `.docs/README.md`; `.docs/architecture.md:267` documents `others`; `.docs/nutrition-tracking.md` and `nutrition_tracker/DOCS.md` updated; no backlog item to move (analysis says none); manual cases NT-ADD-009, NT-ADD-031, NT-OFF-008 updated; `screenshots/tracker-add.png` rewritten.

## Beyond the criteria

- Nothing done that wasn't asked for. The refill loop (`favorites.py:96-98`) goes slightly beyond the analysis' "query with a limit of 30": it queries all other-slot items without a limit and maps them in chunks, which also keeps the section full when invisible recipes drop out. Cost: one grouped scan of the person's entries per dialog open, as the analysis estimated.
- Pick mode lists the slot's products first, then the other meals', not merged by recency; AC-5 asks for no order. A product can show both there and under „Zuletzt gesucht“, as it already could in the normal dialog.
- Security: the route keeps the `Person` dependency and `person_id=?` in the new query; no new route.

## To fix

Nothing.
