# Test plan: „Woche füllen“ plans by portions, not one recipe per day

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md) and the user's decisions in [request.md](request.md). The tests are in the QA commit named in [request.md](request.md).

Common setup of the API tests (`test_ideas.py`, section "Feature 0002"): the week from next Monday (all seven days ahead, whatever today is), recipes made with `ranked(make_recipe, *servings)`, which gives each its own main ingredient (Hähnchenbrust, Rinderhack, Lachsfilet, Spaghetti, Reis, Kartoffeln, Zucchini) and makes the fill pick them in the given order, household 3 unless stated, `POST api/plan/fill {"start": <next Monday>}`. Day numbers below: 0 = Monday.

## Cases

| AC | Case | Kind | File | Test |
|---|---|---|---|---|
| AC-1 | 7 recipes of 4, household 3: Mon–Wed and Fri–Sun cook 4 (no `leftover_of`), Thursday holds 3 entries of 1 portion whose `leftover_of` are Mon, Tue, Wed and whose recipes are theirs; response `added` 6, `leftover_days` 1, `empty` 0, 9 ids = every entry of the week; no slot | API | `meal_planner/tests/test_ideas.py` | `test_the_surplus_of_three_days_becomes_a_leftover_day` |
| AC-1 / AC-2 | Edge: a recipe of 8 ranked first: Tuesday eats 3 of it, Thursday its last 2 plus 1 of Wednesday's (oldest first, one cook day split over two Reste-Tage); Monday `eats` 3; `added` 5, `leftover_days` 2 | API | `meal_planner/tests/test_ideas.py` | `test_a_surplus_is_taken_oldest_first_over_two_leftover_days` |
| AC-2 | A recipe of 6 ranked first: Tuesday holds one entry of it with `servings` 3, `leftover_of` = Monday's entry, `leftover_day` Monday; Monday `eats` 3; Saturday then eats Wed–Fri's 1 + 1 + 1; `added` 5, `leftover_days` 2 | API | `meal_planner/tests/test_ideas.py` | `test_a_big_recipe_gives_the_next_day_its_leftovers` |
| AC-3 | Recipe of 6 on Monday, Tuesday taken by hand: Wednesday eats its 3 (a leftover jumps over a taken day); `leftover_days` 2 | API | `meal_planner/tests/test_ideas.py` | `test_leftovers_are_planned_at_most_three_days_after_their_cook_day[taken0-2-2]` |
| AC-3 | Boundary: Tuesday and Wednesday taken: Thursday, exactly 3 days after, still eats them; `leftover_days` 1 | API | `meal_planner/tests/test_ideas.py` | `…[taken1-3-1]` |
| AC-3 | Beyond: Tue–Thu taken: Friday (4 days after) gets no leftovers, it cooks; Monday `eats` 6; the days planned by hand keep only their entry; `leftover_days` 0 | API | `meal_planner/tests/test_ideas.py` | `…[taken2-None-0]` |
| AC-3 | The analysis' example: recipes of 4, Tue and Wed taken: Monday's 1 portion is planned nowhere (not on Friday), every leftover entry lies 1–3 days after its cook day and points at an entry of this fill; `leftover_days` 1 (Sunday) | API | `meal_planner/tests/test_ideas.py` | `test_no_leftover_lies_more_than_three_days_after_its_cook_day` |
| Decision 4 | A recipe of 6 planned by hand on Monday: its surplus is not used, Tuesday cooks 4, no entry has `leftover_of` = the hand entry; `leftover_days` 1 | API | `meal_planner/tests/test_ideas.py` | `test_the_surplus_of_meals_planned_by_hand_is_not_used` |
| AC-4 | After the fill of AC-1: every day of the week has entries, no day's `eats` sum is below 3, Mon–Thu sum to exactly 3 (see the note on AC-4 below) | API | `meal_planner/tests/test_ideas.py` | `test_every_filled_day_feeds_the_household` |
| AC-4 | In the planner: no `.chip.warn` („Portion fehlt“ / „Portionen fehlen“) after the fill | UI (`-m ui`) | `meal_planner/tests/test_ui.py` | `test_fill_the_week_with_a_leftover_day_and_undo` |
| AC-5 | No household (`persons: null`): 7 cook entries of 4, none with `leftover_of`; `added` 7, `leftover_days` 0, `empty` 0 | API | `meal_planner/tests/test_ideas.py` | `test_without_a_household_every_day_cooks_a_whole_recipe` |
| AC-5 | Household 3 and `servings: 3`: 7 entries of 3, no leftover entry, `leftover_days` 0 | API | `meal_planner/tests/test_ideas.py` | `test_servings_for_the_household_leave_nothing_over` |
| AC-5 | Edge: recipes of 2 for 3 have no surplus: 7 cook entries, no leftover entry | API | `meal_planner/tests/test_ideas.py` | `test_recipes_smaller_than_the_household_leave_nothing_over` |
| AC-5 / AC-8 | No household: the sheet text, a fill toast „2 Gerichte eingeplant · für 5 Tage passte nichts“ without „Reste-Tag“, no leftover chip | UI (`-m ui`) | `meal_planner/tests/test_ui.py` | `test_fill_the_week_without_a_household_says_so` |
| AC-6 | `meal: "Mittag"`, a dinner („Pizza“, Abend) on Thursday: Thursday's 3 leftover entries are „Mittag“, the dinner stays unchanged | API | `meal_planner/tests/test_ideas.py` | `test_leftover_days_take_the_chosen_slot` |
| AC-6 | `meal: "Mittag"`, a lunch („Kantine“) on Thursday: Thursday keeps only that entry; with the 3-day limit no Reste-Tag comes together that week (`added` 6, `leftover_days` 0); every new entry is „Mittag“ | API | `meal_planner/tests/test_ideas.py` | `test_a_day_with_lunch_planned_gets_no_leftovers` |
| AC-7 | Deleting the returned ids in the order returned (as „Rückgängig“ does) leaves `GET api/plan` equal to before, including an entry planned by hand | API | `meal_planner/tests/test_ideas.py` | `test_undo_removes_every_entry_of_the_fill[as returned]` |
| AC-7 | The same in reverse order (cook entries deleted last) | API | `meal_planner/tests/test_ideas.py` | `test_undo_removes_every_entry_of_the_fill[reversed]` |
| AC-7 | „Rückgängig“ in the toast: no card left, `GET api/plan` of the week is empty | UI (`-m ui`) | `meal_planner/tests/test_ui.py` | `test_fill_the_week_with_a_leftover_day_and_undo` |
| AC-8 | Household 3: the sheet reads „Was ein Rezept mehr ergibt, als 3 Personen essen, kommt als Reste-Tag in den nächsten Tagen dran.“; toast „6 Gerichte eingeplant · 1 Reste-Tag“; 9 cards; Thursday's chips „Reste vom Mo.“, „Reste vom Di.“, „Reste vom Mi.“; Monday „4 Portionen · Meal Prep“; 6 cart chips (leftovers aren't shopped for) | UI (`-m ui`) | `meal_planner/tests/test_ui.py` | `test_fill_the_week_with_a_leftover_day_and_undo` |
| AC-8 | Without household: „Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) plant jeder Tag ein ganzes Rezept.“, no „Reste-Tag“ in the sheet | UI (`-m ui`) | `meal_planner/tests/test_ui.py` | `test_fill_the_week_without_a_household_says_so` |
| – | Manual: Reste-Tag layout on a phone, „Gegessen?“ on a leftover with the tracker linked, HA sensors, the shopping list buying only cook days | manual | `.tests/essensplaner/06-planner.md` | MP-PLAN-031 |

Kinds: API, logic (pure function), migration, UI (`-m ui`), JS (pure frontend function through the `js` fixture), manual.

Implied cases without a new test, and why:
- **Migration:** none; no table or column changes (`plan.leftover_of` exists).
- **Backup and restore:** no new data; leftover links are already in the backup and covered by its existing tests.
- **Per person / the other add-on:** the Essensplaner has no persons; the link (0042) is unchanged, „Gegessen?“ already works on leftover entries (manual check in MP-PLAN-031).
- **Offline, German number formats:** nothing new; the fill runs on the server, the only number in the UI is the household size in the sheet text.
- **Shopping, swap, moving a filled cook day:** unchanged code paths for meal-prep entries, covered by `test_household.py`, `test_ideas.py::test_swapping_an_entry_takes_the_next_suggestion` and the planner tests.

### Note on AC-4

AC-4 says "the `eats` of each filled day's entries add up to exactly 3". With the algorithm of the analysis (and its own example table, 24 portions for 21 meals), Friday to Sunday cook 4 each and their surplus finds no day before the week ends, so their `eats` is 4. The criterion is not satisfiable as written for those days. The test checks what AC-4 means for the user (no day is short, so no „fehlt“ chip; at least 3 everywhere) and exactly 3 on the days whose surplus went into the Reste-Tag (Mon–Thu); it does not pin Fri–Sun.

## Existing tests changed

- `meal_planner/tests/test_ideas.py::test_a_week_is_filled_from_chosen_collections_in_one_slot_for_the_household` (AC-1): its second fill compared the whole response; it now expects `{"added": 0, "ids": [], "empty": 5, "leftover_days": 0}`.

Existing tests that keep their expectations (checked against a throw-away reference implementation of the analysis' algorithm, not committed): `test_household.py::test_week_filling_takes_the_recipes_servings`, `test_ideas.py::test_a_week_is_filled_without_repeating_the_main_ingredient`, `test_seasons.py`, `test_ui.py::test_fill_the_week_from_one_collection_for_lunch` (recipes of 2 for 3: no surplus), `test_ui.py::test_fill_the_week_and_swap_a_day` (no household). The `fill-week` screenshot (`test_screenshots.py`, `-m screenshots`) is rewritten by the implementation, as the analysis says.

## Manual checks

In `.tests/essensplaner/06-planner.md`, new case **MP-PLAN-031** (and the counts in `.tests/README.md`): the sheet and toast on a real phone, three leftover cards on one day at 390 px, the shopping list buying only the cook days, „Gegessen?“ on a leftover with the Ernährungstagebuch linked (real HA), the „Heute“/„Morgen“ sensors on a Reste-Tag, and the sheet without a household.

## Expected failures before the implementation

```
FAILED test_ideas.py::test_a_week_is_filled_from_chosen_collections_in_one_slot_for_the_household  (changed: no leftover_days in the answer)
FAILED test_ideas.py::test_the_surplus_of_three_days_becomes_a_leftover_day            KeyError: 'leftover_days'
FAILED test_ideas.py::test_a_big_recipe_gives_the_next_day_its_leftovers               [(…, 6, 6, None)] == [(…, 6, 3, None)]  (Monday eats all 6)
FAILED test_ideas.py::test_a_surplus_is_taken_oldest_first_over_two_leftover_days      (…, 8, 8) == (…, 8, 3)
FAILED test_ideas.py::test_leftovers_are_planned_at_most_three_days_after_their_cook_day[taken0-2-2]   [] == [2]  (no leftover entry)
FAILED test_ideas.py::test_leftovers_are_planned_at_most_three_days_after_their_cook_day[taken1-3-1]   [] == [3]
FAILED test_ideas.py::test_leftovers_are_planned_at_most_three_days_after_their_cook_day[taken2-None-0] KeyError: 'leftover_days'
FAILED test_ideas.py::test_no_leftover_lies_more_than_three_days_after_its_cook_day     KeyError: 'leftover_days'
FAILED test_ideas.py::test_the_surplus_of_meals_planned_by_hand_is_not_used             KeyError: 'leftover_days'
FAILED test_ideas.py::test_every_filled_day_feeds_the_household                         [4, 4, 4, 4] == [3, 3, 3, 3]
FAILED test_ideas.py::test_without_a_household_every_day_cooks_a_whole_recipe           KeyError: 'leftover_days'
FAILED test_ideas.py::test_servings_for_the_household_leave_nothing_over                KeyError: 'leftover_days'
FAILED test_ideas.py::test_recipes_smaller_than_the_household_leave_nothing_over        KeyError: 'leftover_days'
FAILED test_ideas.py::test_leftover_days_take_the_chosen_slot                           KeyError: 'leftover_days'
FAILED test_ideas.py::test_a_day_with_lunch_planned_gets_no_leftovers                   KeyError: 'leftover_days'
FAILED test_ideas.py::test_undo_removes_every_entry_of_the_fill[as returned]            KeyError: 'leftover_days'
FAILED test_ideas.py::test_undo_removes_every_entry_of_the_fill[reversed]               KeyError: 'leftover_days'
FAILED test_ui.py::test_fill_the_week_with_a_leftover_day_and_undo      Locator expected to contain text 'Was ein Rezept mehr ergibt, als 3 Personen essen, …'
FAILED test_ui.py::test_fill_the_week_without_a_household_says_so       Locator expected to contain text 'Ohne Haushaltsgröße (Sammlungen → ⋮ → Haushalt) …'
```

Existing tests: 878 passed, 1 skipped (only the 17 listed `test_ideas.py` tests fail). UI tests: run (Edge); the 2 new ones fail as above, the existing fill tests pass. With a throw-away reference implementation of the analysis' algorithm all 19 new tests and the changed one pass. `ruff check .`: clean.
