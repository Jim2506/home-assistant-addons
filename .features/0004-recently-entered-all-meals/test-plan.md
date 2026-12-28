# Test plan: „Eintragen“ shows what was entered recently in any meal

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

## Cases

| AC | Case | Kind | File | Test |
|---|---|---|---|---|
| AC-1 | `GET api/recent?slot=evening` answers `{entered, others, searched}`; `others` = Brot (noon, 2 × Scheibe) then Haferflocken (morning, 3 × Esslöffel, the latest of two morning entries), latest first, product fields as in `entered`; `entered` = Skyr only, `searched` unchanged; from `morning` the others are Skyr, Brot | API | `nutrition_tracker/tests/test_api.py` | `test_recent_lists_the_other_meals_below_the_slots_own` |
| AC-1 | An item already in `entered` is not repeated in `others`, though eaten later in another slot; a deleted entry doesn't count | API | `nutrition_tracker/tests/test_api.py` | `test_recent_others_leave_out_the_slots_own_and_deleted_entries` |
| AC-1 | At most 10 rows, and still 10 when the 5 latest entries of other slots are all in `entered` (the drop must not leave the section short) | API | `nutrition_tracker/tests/test_api.py` | `test_recent_others_are_at_most_ten_after_leaving_out_the_slots_own` |
| AC-1 | An own recipe from another meal: `recipe: true`, `last_amount` 1.5, `last_unit` „portion“, before an older product | API | `nutrition_tracker/tests/test_recipes.py` | `test_recent_others_list_recipes_with_their_last_amount` |
| AC-1 | An Essensplaner recipe eaten at Abend is in `others` at Frühstück (`planner: true`, values from the entry's copy), without a call to the Essensplaner | API | `nutrition_tracker/tests/test_planner.py` | `test_an_essensplaner_recipe_of_another_meal_is_in_the_others` |
| AC-2 | Per person: Ben's entries never in Anna's `others` and the other way round; quick entries (no product/recipe) left out | API | `nutrition_tracker/tests/test_api.py` | `test_recent_others_are_private_and_without_quick_entries` |
| AC-2 | A shared recipe Ben entered drops out of his `others` once it is no longer shared | API | `nutrition_tracker/tests/test_recipes.py` | `test_recent_others_leave_out_recipes_no_longer_visible` |
| AC-3 | „Abend eintragen“: headings „Kürzlich eingetragen · Abend“, „Kürzlich eingetragen · andere Mahlzeiten“, „Zuletzt gesucht“ in this order; Haferflocken with „3 × Esslöffel“ and one „Noch einmal eintragen“; Mittag (no own entries) shows only „andere Mahlzeiten“ (Skyr, Haferflocken, latest first) and „Zuletzt gesucht“, no empty note; with nothing at all the empty note „Suche ein Lebensmittel oder scanne einen Strichcode.“ | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_recently_entered_at_other_meals_in_the_add_dialog` |
| AC-4 | „+“ on Haferflocken (Frühstück, 3 × Esslöffel) in „Abend eintragen“: toast „Haferflocken eingetragen“, an entry at Abend with 3 × Esslöffel (checked through the API: slot `evening`), „Rückgängig“ removes it | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_plus_on_an_item_of_another_meal_enters_it_in_the_dialogs_meal` |
| AC-5 | Recipe editor → „Zutat suchen“ with empty search: one heading „Kürzlich eingetragen“ with Milch (Frühstück) and Proteinpulver (Abend), not the recipe Kakao (Mittag), no „Noch einmal eintragen“; tapping Proteinpulver adds it to the recipe, the name typed stays | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_recently_entered_products_when_picking_an_ingredient` |
| AC-6 | Offline with a current copy: „andere Mahlzeiten“ shows, „+“ queues the entry at Abend („1 Änderung warten“), sent once online | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_other_meals_and_plus_work_offline_from_the_copy` |
| AC-6 | A phone copy without `others` (the previous version's) renders „Kürzlich eingetragen · Abend“ and „Zuletzt gesucht“ without a JavaScript error | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_an_old_copy_of_the_recent_items_without_others_still_shows` |
| AC-3, AC-4 | Real phone: 20 + 10 rows with thumbnails, own and Essensplaner recipes from other meals, „+“ with the Essensplaner stopped, pick mode | manual | `.tests/ernaehrungstagebuch/04-adding-food.md` | NT-ADD-031 (new) |
| AC-3, AC-4 | Updated flow per meal and the other meals; „+“ from „andere Mahlzeiten“ goes into the dialog's meal | manual | `.tests/ernaehrungstagebuch/04-adding-food.md` | NT-ADD-009 (changed) |
| AC-6 | Offline search and recent lists from the copy, right after the update | manual | `.tests/ernaehrungstagebuch/09-offline.md` | NT-OFF-008 (changed) |

Implied cases and why they have no test of their own:

- **Migration, backup and restore:** none needed; no schema change, `others` is computed from `entries` (analysis „Data and upgrade“).
- **Per-person isolation:** AC-2 tests above (`ben` fixture).
- **Essensplaner missing:** the Essensplaner rows come from the entry's copy; `test_an_essensplaner_recipe_of_another_meal_is_in_the_others` asserts no call is made. „+“ with the Essensplaner stopped is manual (NT-ADD-031), as it is today for the meal's own section.
- **German number formats:** amounts are shown through the existing `amountText()`; „3 × Esslöffel“ and „150 g“ are asserted in the UI tests. No new number input.

## Existing tests changed

None. `entered` and `searched` keep their shape, so `test_recent_per_slot_with_last_amount`, `test_recent_lists_recipes_with_their_last_amount`, `test_recent_leaves_out_recipes_no_longer_visible`, `test_an_essensplaner_recipe_is_in_kuerzlich_eingetragen` and the UI tests with „Noch einmal eintragen“ (each has only one row with „+“ in its dialog) stay as they are. Manual cases NT-ADD-009 and NT-OFF-008 were changed (the old NT-ADD-009 expected „Skyr not listed (other meal)“); `.tests/README.md` counts updated.

## Manual checks

- NT-ADD-031 (new, `.tests/ernaehrungstagebuch/04-adding-food.md`): the long list on a 390 px phone in the Companion app, recipes and Essensplaner recipes from other meals, „+“ with the Essensplaner stopped, pick mode.
- NT-ADD-009 (changed): the whole flow per meal on a real install.
- NT-OFF-008 (changed): offline on a phone, including the first open after the update.
- The screenshot `screenshots/tracker-add.png` may change: rerun `pytest -m screenshots` after the implementation.

## Expected failures before the implementation

```
FAILED tests/test_api.py::test_recent_lists_the_other_meals_below_the_slots_own              - assert {'entered','searched'} == {'entered','others','searched'}
FAILED tests/test_api.py::test_recent_others_leave_out_the_slots_own_and_deleted_entries     - KeyError: 'others'
FAILED tests/test_api.py::test_recent_others_are_at_most_ten_after_leaving_out_the_slots_own - KeyError: 'others'
FAILED tests/test_api.py::test_recent_others_are_private_and_without_quick_entries           - KeyError: 'others'
FAILED tests/test_planner.py::test_an_essensplaner_recipe_of_another_meal_is_in_the_others   - KeyError: 'others'
FAILED tests/test_recipes.py::test_recent_others_list_recipes_with_their_last_amount         - KeyError: 'others'
FAILED tests/test_recipes.py::test_recent_others_leave_out_recipes_no_longer_visible         - KeyError: 'others'
7 failed, 441 passed, 103 deselected

-m ui (Edge):
FAILED tests/test_ui.py::test_recently_entered_at_other_meals_in_the_add_dialog          - #ar h4: ['Kürzlich eingetragen · Abend', 'Zuletzt gesucht'], no „andere Mahlzeiten“
FAILED tests/test_ui.py::test_plus_on_an_item_of_another_meal_enters_it_in_the_dialogs_meal - no „andere Mahlzeiten“ section to tap „+“ in (timeout)
FAILED tests/test_ui.py::test_recently_entered_products_when_picking_an_ingredient       - #ar h4: [] (recent list hidden in pick mode)
FAILED tests/test_ui.py::test_other_meals_and_plus_work_offline_from_the_copy            - no „andere Mahlzeiten“ section (timeout)
PASSED tests/test_ui.py::test_an_old_copy_of_the_recent_items_without_others_still_shows - a regression guard: today's code ignores the missing key; it must keep doing so
4 failed, 1 passed
```

Existing tests: 441 passed (only the 7 new API tests fail). UI tests: run with the installed Edge (the new ones only; Playwright's Chromium is not installed here). `ruff check .`: clean.
