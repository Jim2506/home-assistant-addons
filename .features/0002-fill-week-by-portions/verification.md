# Verification: „Woche füllen“ plans by portions, not one recipe per day

**Result: passed** (2026-12-28, at `23e6827`)

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `test_ideas.py::test_the_surplus_of_three_days_becomes_a_leftover_day`, `::test_a_surplus_is_taken_oldest_first_over_two_leftover_days` (pass) | `meal_planner/app/ideas.py:214-244` (pool `surplus`, Reste-Tag before a pick at :221, one `insert_plan(..., leftover_of=...)` per cook day used at :223-228, `cooked + leftovers` returned at :244); `meal_planner/app/routes/plan.py:99-101` (`{added, ids, empty, leftover_days}`) |
| AC-2 | met | `test_ideas.py::test_a_big_recipe_gives_the_next_day_its_leftovers` (pass; checks `servings` 3, `leftover_of`, `leftover_day` and Monday's `eats` 3) | `meal_planner/app/ideas.py:239-242` (surplus `n - persons`), :221-229 |
| AC-3 | met | `test_ideas.py::test_leftovers_are_planned_at_most_three_days_after_their_cook_day[taken0-2-2, taken1-3-1, taken2-None-0]`, `::test_no_leftover_lies_more_than_three_days_after_its_cook_day` (pass) | `meal_planner/app/ideas.py:191` (`LEFTOVER_DAYS = 3`), :220 (age filter `(day - cook day).days <= 3` on each free day; taken days are skipped, so a leftover may jump over them) |
| AC-4 | met (as corrected at QA) | `test_ideas.py::test_every_filled_day_feeds_the_household` (pass), `test_ui.py::test_fill_the_week_with_a_leftover_day_and_undo` (`.chip.warn` count 0; pass) | a Reste-Tag takes exactly `persons` portions (`ideas.py:222-228`); the planner's existing `missingChip` (`planner.js:78`) |
| AC-5 | met | `test_ideas.py::test_without_a_household_every_day_cooks_a_whole_recipe`, `::test_servings_for_the_household_leave_nothing_over`, `::test_recipes_smaller_than_the_household_leave_nothing_over`, `test_ui.py::test_fill_the_week_without_a_household_says_so` (pass) | `ideas.py:221` and :241 (`persons and ...`: no household, no pool); `n > persons` false for servings 3 |
| AC-6 | met | `test_ideas.py::test_leftover_days_take_the_chosen_slot`, `::test_a_day_with_lunch_planned_gets_no_leftovers` (pass) | `ideas.py:224` (`meal=meal` on leftover entries); `taken` query unchanged (`ideas.py:209-210`) |
| AC-7 | met | `test_ideas.py::test_undo_removes_every_entry_of_the_fill[as returned, reversed]`, `test_ui.py::test_fill_the_week_with_a_leftover_day_and_undo` (pass) | `ids` = cook + leftover entries (`ideas.py:244`); undo deletes every id (`planner.js:295-297`); `plan.delete_entry` unlinks leftovers of a deleted cook day (`plan.py:161-168`) |
| AC-8 | met | `test_ui.py::test_fill_the_week_with_a_leftover_day_and_undo`, `::test_fill_the_week_without_a_household_says_so` (pass) | sheet text `meal_planner/app/static/js/views/planner.js:265-272` (household loaded with `household()`), toast :293; „Reste vom …“ chip and „· Meal Prep“ existing at :86-87 |

## Tests since QA

`git diff f6209da HEAD -- '*/tests/*' shared/tests`: only `nutrition_tracker/tests/test_ui.py::test_a_week_that_fails_to_load_isnt_called_not_on_the_phone` was added, by the merge of fix BUG-062 (f14d15f, also on `main`), a new test, not a change to a QA or existing test. No Essensplaner test changed since QA. The one existing test the QA commit changed (`test_a_week_is_filled_from_chosen_collections_in_one_slot_for_the_household`, `leftover_days: 0` added to the expected answer) is listed in `test-plan.md` and only extends the assertion.

## Runs

```
meal_planner:       pytest -q        895 passed, 1 skipped, 134 deselected in 63.63s
                    pytest -q -m ui  121 passed, 909 deselected in 191.15s (Edge)
nutrition_tracker:  pytest -q        441 passed, 94 deselected in 42.62s
                    pytest -q -m ui  1 failed, 89 passed, 447 deselected in 158.18s
                                     (test_select_bar_names_the_count_on_one_line: flaky, existing before this
                                     branch, not touched by it; failed 1 of 6 runs alone at test_ui.py:296,
                                     reported as a new bug)
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

The tracker is in the branch diff only through the merged BUG-062 fix; the feature itself changes no tracker file and no shared file.

## Release checklist

- [x] Version bump and `CHANGELOG.md` section in each changed add-on: Essensplaner 0.42.7 → 0.43.0 (minor), section `## 0.43.0` on top, English with German labels. Tracker unchanged by the feature (0.15.8; the merged BUG-062 fix is released by `/bugfix`).
- [x] Shared files edited in `shared/` and synced: none changed by the feature; `--check` clean.
- [x] Migration step and test, `REFERENCES`: no schema change (`plan.leftover_of` exists).
- [x] German UI and error texts: sheet and toast German; no new request field (`PlanFillIn` unchanged), no new option.
- [x] Frontend conventions: markup through `html` (the sheet sentence is a plain string interpolated and escaped), relative `api(...)` URLs, no colours, icons or `confirm()`/`alert()` added, no inline handlers.
- [x] Docs: decision 0093 (links the feature folder, linked in `.docs/README.md`), `architecture.md` (`POST api/plan/fill` row and the planner summary), `DOCS.md` (Reste-Tage, 3 days, „Portionen“ = household size), backlog: nothing to move, `.tests/essensplaner/06-planner.md` MP-PLAN-031 with counts in `.tests/README.md`, `screenshots/fill-week.png` rewritten.

## Beyond the criteria

- `.docs/README.md` also gains the missing index line for 0092 (stated in `implementation.md`; harmless).
- The sheet reads the household with `household()` (cached once per page load, updated by `setHousehold` on this device). If the size is changed on another phone after this one loaded it, the sheet text can disagree with what the server does; the server always reads the current size, and the toast names the Reste-Tage, so the result is still visible. Same caching as the planner's existing „fehlt“ chip; not a criterion failure.
- Security: no new route; `POST api/plan/fill` keeps its validation (`PlanFillIn`) and its `tx(immediate=True)`. The Essensplaner has no per-person data.
- Everything promised under „Where it fits“ is there: same chip, sheet and undo toast, „Reste vom …“ chips on Thursday, „4 Portionen · Meal Prep“ on the cook days, no cart chip on leftovers (UI test counts 6 cart chips).

## To fix

Nothing.
