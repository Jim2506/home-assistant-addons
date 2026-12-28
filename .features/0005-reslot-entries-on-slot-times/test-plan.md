# Test plan: Changing „Mittag ab“ / „Abend ab“ moves the existing entries to the matching meal

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

Ernährungstagebuch only; all files under `nutrition_tracker/tests/`. Helpers added: `slot_times()` and `slots_by_id()` in `test_api.py`; `seed_quick()`, `slot_of()`, `wait_for_slot()`, `set_slot_times()` in `test_ui.py`.

## Cases

| AC | Case | Kind | File | Test |
|---|---|---|---|---|
| AC-1 | 15:00 without a slot (Abend under 11:00 / 15:00), „Abend ab“ 17:00: 200, `moved` = `[{id, day, from: "evening", to: "noon"}]`, diary slot `noon`, `slots.noon.kcal` 420, `slots.evening.kcal` 0; the answer has the new times; `GET api/profile` has no `moved` | API | `test_api.py` | `test_changing_the_slot_times_moves_an_entry_that_followed_them` |
| AC-1 | All days (Gate A decision): entries on 1, 10, 21, 24 Dec; earlier borders move into the later meal (10:30 → Mittag exactly on the new border, 14:00 → Abend), later borders back into the earlier one; an entry that stays in its meal (19:00) is not in `moved` | API | `test_api.py` | `test_changing_the_slot_times_moves_entries_of_every_day_and_in_both_directions` |
| AC-1 | Error: „Mittag ab“ 17:00, „Abend ab“ 16:00 → 400 „Abend muss später beginnen als Mittag.“ and no entry changes; the next valid save moves it | API | `test_api.py` | `test_slot_times_in_the_wrong_order_are_refused_and_move_nothing` |
| AC-2 | 10:30 as Mittag, 16:00 as Mittag, 08:00 moved to Abend with „Verschieben“: five changes of the times, each `moved: []`, slots unchanged | API | `test_api.py` | `test_an_entry_whose_meal_was_chosen_apart_from_its_time_keeps_it` |
| AC-2 | Open question 2 as decided: 12:00 sent with `slot: "noon"` (agrees with the time by chance) moves to Frühstück with „Mittag ab“ 13:00 | API | `test_api.py` | `test_an_entry_that_matched_the_old_times_by_chance_moves` |
| AC-3 | Ben's 15:00 stays Abend and his times stay 11:00 / 15:00 when Anna changes hers; Anna's deleted 15:30 keeps `slot evening, deleted 1`, not in `moved`, and comes back as Abend when restored | API | `test_api.py` | `test_changing_the_slot_times_moves_only_the_persons_entries_not_deleted_ones` |
| AC-4 | First save with the default times plus a kcal goal: `moved: []`; later goals/body change with the same times: `moved: []`, `updated` of every entry unchanged | API | `test_api.py` | `test_saving_the_profile_without_new_slot_times_moves_nothing` |
| AC-5 | Re-slotted entry: slot `noon`, `updated` as before; `PUT api/entries/{id}` with amount 80 and `base` = the old `updated` → 200, 80 g | API | `test_api.py` | `test_a_reslotted_entry_keeps_its_updated_stamp` |
| AC-6 | Profil hint text; „Abend ab“ 17:00 → snackbar „Profil gespeichert · 1 Eintrag neu zugeordnet“ with „Rückgängig“; server slot `noon`; then offline the Tagebuch shows the entry under Mittag from the phone's copy (no fetch) | UI (`-m ui`) | `test_ui.py` | `test_new_slot_times_move_the_entries_and_the_diary_shows_them_at_once` |
| AC-6 | Plural „Profil gespeichert · 2 Einträge neu zugeordnet“ (today and 40 days ago; 10:30 as Mittag doesn't count); a save with nothing moved: „Profil gespeichert“ without a button | UI (`-m ui`) | `test_ui.py` | `test_the_snackbar_counts_moved_entries_and_says_nothing_extra_when_none_moved` |
| AC-7 | „Rückgängig“: server slot back to `evening`, profile keeps 17:00 (also in the field), Tagebuch shows it under Abend; saving again: „Profil gespeichert“, slot stays `evening` | UI (`-m ui`) | `test_ui.py` | `test_undo_puts_the_moved_entries_back_and_keeps_the_new_times` |
| AC-7 | On the server: the undo's bulk move `{action: "move", ids, slot: from}` works; the times stay; the same times saved again move nothing | API | `test_api.py` | `test_saving_the_same_slot_times_again_after_an_undo_moves_nothing` |
| AC-8 | Entry at 15:00 queued (its PUT aborted, no "online" event), Profil „Abend ab“ 17:00 → „Speichern“: the entry's PUT goes before `PUT api/profile`, snackbar counts it, server has it as 15:00 / `noon` | UI (`-m ui`) | `test_ui.py` | `test_an_entry_waiting_on_this_phone_is_sent_before_the_slot_times_are_saved` |
| implied | Backup after a re-slot carries the new slot; a restore by a person with other times (Ben, 11:00 / 15:00, profile kept) inserts it as it is (15:00 / `noon`) | API | `test_backup.py` | `test_a_backup_keeps_the_meals_moved_by_new_slot_times_and_a_restore_moves_nothing` |

Implied cases without a new test:

- Migration: none (no table, column or `REFERENCES` change); `test_migrations.py` and `test_references.py` stay as they are.
- Link with the Essensplaner: nothing crosses it. A „Gegessen?“ entry follows the same rule (its meal at another time today counts as chosen; on other days its fixed time 08:00 / 12:30 / 19:00 agrees with the default times, so it moves like any entry, the risk named in the analysis). Covered by the AC-2 rule tests; no separate test, so as not to pin that risk.
- Sensors and Bericht: they don't use the slot (analysis), nothing to test.
- German number formats: the times are `HH:MM` from a time input; nothing new.
- 500-id chunks of the undo: the bulk endpoint's limit is tested already; a UI test with more than 500 moved entries would be too slow. Left to review of the code.

## Existing tests changed

None. Existing tests that save a profile after entries (`test_backup.py::test_restoring_twice_adds_nothing_and_overwrites_nothing` resets the times with a goals-only PUT) still hold, since they compare states taken after that save.

## Manual checks

In `.tests/ernaehrungstagebuch/02-profile-and-goals.md`:

- NT-GOAL-013 rewritten (it said the opposite: changed slot times do not move entries; changed by AC-1/AC-2).
- NT-GOAL-019: undo (also automated).
- NT-GOAL-020: an entry waiting on a real phone after flight mode (automated with an aborted request).
- NT-GOAL-021: two phones of one person: an offline change on phone B made before the re-slot on phone A is accepted (AC-5) and keeps the meal it was sent with; a day not opened again on phone B shows the old meal offline.

## Expected failures before the implementation

```
FAILED test_api.py::test_changing_the_slot_times_moves_an_entry_that_followed_them              KeyError: 'moved'
FAILED test_api.py::test_changing_the_slot_times_moves_entries_of_every_day_and_in_both_directions KeyError: 'moved'
FAILED test_api.py::test_an_entry_whose_meal_was_chosen_apart_from_its_time_keeps_it              KeyError: 'moved'
FAILED test_api.py::test_an_entry_that_matched_the_old_times_by_chance_moves                      KeyError: 'moved'
FAILED test_api.py::test_changing_the_slot_times_moves_only_the_persons_entries_not_deleted_ones  KeyError: 'moved'
FAILED test_api.py::test_saving_the_profile_without_new_slot_times_moves_nothing                  KeyError: 'moved'
FAILED test_api.py::test_slot_times_in_the_wrong_order_are_refused_and_move_nothing               KeyError: 'moved'
FAILED test_api.py::test_a_reslotted_entry_keeps_its_updated_stamp      ('evening', …) != ('noon', …): slot not moved
FAILED test_api.py::test_saving_the_same_slot_times_again_after_an_undo_moves_nothing             KeyError: 'moved'
FAILED test_backup.py::test_a_backup_keeps_the_meals_moved_by_new_slot_times_and_a_restore_moves_nothing  KeyError: 'moved'
-m ui:
FAILED test_ui.py::test_new_slot_times_move_the_entries_and_the_diary_shows_them_at_once        hint „Änderst du die Zeiten, …“ not found
FAILED test_ui.py::test_the_snackbar_counts_moved_entries_and_says_nothing_extra_when_none_moved  toast „Profil gespeichert“, expected „… · 2 Einträge neu zugeordnet“
FAILED test_ui.py::test_undo_puts_the_moved_entries_back_and_keeps_the_new_times                toast „Profil gespeichert“, expected „… · 1 Eintrag neu zugeordnet“
FAILED test_ui.py::test_an_entry_waiting_on_this_phone_is_sent_before_the_slot_times_are_saved  toast „Profil gespeichert“, expected „… · 1 Eintrag neu zugeordnet“
```

Existing tests: 441 passed (only the 10 new offline tests fail). UI tests: run (Edge), the 4 new ones fail as above. `ruff check .`: clean.
