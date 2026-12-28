# Verification: Changing „Mittag ab“ / „Abend ab“ moves the existing entries to the matching meal

**Result: passed** (2026-12-28, at `9dd64d2`)

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `test_api.py::test_changing_the_slot_times_moves_an_entry_that_followed_them`, `…_moves_entries_of_every_day_and_in_both_directions`, `test_slot_times_in_the_wrong_order_are_refused_and_move_nothing` (pass) | `nutrition_tracker/app/profiles.py:36-57` (rule at :54, all non-deleted entries of the person at :52, update at :56); `app/routes/profile.py:26-29` (400 check before the service, answer with `moved`) |
| AC-2 | met | `test_an_entry_whose_meal_was_chosen_apart_from_its_time_keeps_it`, `test_an_entry_that_matched_the_old_times_by_chance_moves` (pass) | `profiles.py:54`: moves only when `slot == slot_at(time, old)`; `old` is the stored profile read inside the same transaction (`profiles.py:44`, defaults 11:00 / 15:00 when no row exists, `profiles.py:7-16`) |
| AC-3 | met | `test_changing_the_slot_times_moves_only_the_persons_entries_not_deleted_ones` (pass) | `profiles.py:52`: `WHERE person_id=? AND deleted=0`; the UPDATE only touches ids from that select |
| AC-4 | met | `test_saving_the_profile_without_new_slot_times_moves_nothing` (pass) | `profiles.py:49-50`: returns `[]` before touching entries when both times are unchanged |
| AC-5 | met | `test_a_reslotted_entry_keeps_its_updated_stamp` (pass) | `profiles.py:56`: `UPDATE entries SET slot=?` only, `updated` untouched |
| AC-6 | met | `test_ui.py::test_new_slot_times_move_the_entries_and_the_diary_shows_them_at_once`, `test_the_snackbar_counts_moved_entries_and_says_nothing_extra_when_none_moved` (pass, `-m ui`) | `app/static/js/views/profile.js:35` (hint), `:138-140` (copy updated, singular/plural toast via `count()` at :83, plain toast when none moved); `app/static/js/store.js:296-304` (`reslotted` writes the new slots into the phone's copy) |
| AC-7 | met | `test_undo_puts_the_moved_entries_back_and_keeps_the_new_times` (UI), `test_api.py::test_saving_the_same_slot_times_again_after_an_undo_moves_nothing` (pass) | `profile.js:145-155` (`moveBack`: queued `entries/bulk` move per old slot, chunks of 500, effects for the entries on the phone; profile not touched) |
| AC-8 | met | `test_an_entry_waiting_on_this_phone_is_sent_before_the_slot_times_are_saved` (pass, `-m ui`; asserts request order entries → profile) | `profile.js:126`: `await flush()` before the PUT; `flush` (`store.js:355`) catches its own errors, so an offline phone falls through to the PUT's offline message |

Also covered: `test_backup.py::test_a_backup_keeps_the_meals_moved_by_new_slot_times_and_a_restore_moves_nothing` (pass); restore does not go through `save_profile`.

## Tests since QA

Unchanged: `git diff 6cd160a HEAD -- '*/tests/*' shared/tests` is empty. `implementation.md` says the same.

## Runs

```
meal_planner:       not touched by the diff (no file under meal_planner/ or shared/ changed); not run
nutrition_tracker:  pytest -q        454 passed, 113 deselected in 22.91s
                    pytest -q -m ui  107 passed, 460 deselected in 180.80s (Edge)
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] Version bump and `CHANGELOG.md` section: Ernährungstagebuch 0.16.0 → 0.18.0 (minor), `## 0.18.0` at the top of `CHANGELOG.md`, English with German labels. 0.17.0 is skipped on purpose because the open branch of feature 0004 claims it (deviation recorded in `implementation.md`); whichever branch merges second has to check the numbers again.
- [x] Shared files: none changed; Essensplaner untouched.
- [x] Schema: no change, so no migration, no `REFERENCES` change (as the analysis said).
- [x] German UI text (hint, toast); no new request field (no `FIELD_LABELS`), no new option (no translations).
- [x] Frontend: `html` tag, no inline handlers, no `confirm()`/`alert()`, undo via `toast(…, {action: 'Rückgängig'})`, relative `api('profile')`, no colours or icons added.
- [x] Docs: decision 0096 (links the feature folder, extends 0038), linked in `.docs/README.md` (0095 is the open feature 0004's number); `architecture.md` `PUT api/profile` row updated; `DOCS.md` Mahlzeiten paragraph; no backlog item existed; manual scenarios NT-GOAL-013, 019–021 in `.tests/ernaehrungstagebuch/02-profile-and-goals.md`.

## Beyond the criteria

- The profile INSERT moved from the route into `profiles.save_profile` (routes → services, 0084), as the analysis planned. The read of the old times and the write are in one `tx(immediate=True)`; `q()` inside it uses the same connection (`db.py:29-47`).
- Also in the diff: BUG-075 (default time of other days) and BUG-076 (stale manual scenarios), filed by the analysis and QA steps, renumbered from 073/074 because of other open branches.
- Security: `PUT api/profile` keeps its `Person` dependency; the select and the update are limited to `person_id = me`, and `moved` lists only the person's own ids. No new input.
- "Where it fits" is kept: no new screen or button, the hint sits under „Mahlzeiten“, the snackbar is the app's usual undo.
- Observation (not a failure): if this phone's `flush()` keeps a change back because the server answered with an error or 502–504 (it stays queued for a retry), the profile is still saved and that entry later arrives with its old slot, like a change from another phone. The analysis accepts this for other phones only; it is rare and an edge case.

## To fix

Nothing.
