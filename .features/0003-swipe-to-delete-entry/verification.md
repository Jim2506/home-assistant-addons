# Verification: Swipe left on a diary entry to delete it

**Result: passed** (2026-12-28, at `452adaa`)

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `test_a_full_left_swipe_deletes_the_entry_at_once` (passes), `test_frontend.py::test_diary_entries_swipe_with_a_registered_action` (passes) | `nutrition_tracker/app/static/js/swipe.js:93` (40 % of the width, at least 60 px, `abs(dy) < -dx/2`), `swipe.js:89,101-106` (the click after a drag is dropped), `views/diary.js:82` (`data-swipe` on the entry button), `views/diary.js:128` (handler), `views/entry-form.js:311-320` (`deleteEntryWithUndo`: `deleteEntryNow`, render, no dialog, no question) |
| AC-2 | met | `test_a_swipe_delete_can_be_undone` (passes) | `views/entry-form.js:316-319`: the same snackbar and bulk `restore` as the sheet; the sheet's `deleteEntry` now calls the same function (`entry-form.js:321`) |
| AC-3 | met | `test_short_right_and_vertical_drags_delete_and_open_nothing` (passes) | `swipe.js:75-76` (direction lock on the first 10 px: right or mostly vertical lets go), `swipe.js:93-94` (short or diagonal: slides back), `css/app.css:141` (`touch-action: pan-y`) |
| AC-4 | met | `test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back` (passes), `test_a_render_under_way_during_a_swipe_keeps_the_drag` (passes) | `swipe.js:23-32,77-80` (layer and `translateX`), `swipe.js:34-42` (slide back), `app.js:23` (layer markup: `icon('delete')` + „Löschen“), `css/app.css:142-145` (`var(--error-color)`); reduced motion: `base.css:53-55` `transition: none !important` beats the inline transition |
| AC-5 | met | `test_tap_keys_and_selection_stay_and_no_swipe_in_selection_mode_or_under_a_sheet`, `test_a_waiting_offline_barcode_row_is_not_swiped_away` (pass), existing `test_edit_mode_moves_and_deletes_several` (passes) | `swipe.js:19,64` (`#dlg[open]`, `#ask[open]`), `views/diary.js:78-80` (selection rows are labels without `data-swipe`), `diary.js:128` (`state.selected` guard), `diary.js:86` (`parkedRow` without `data-swipe`); tap/keys unchanged (`data-act="openEntry"`) |
| AC-6 | met | `test_a_swipe_delete_offline_waits_and_is_sent_later`, `test_a_swipe_delete_offline_can_be_undone_after_it_was_sent` (pass) | unchanged path: `deleteEntryNow` and the restore go through `change()` in `store.js` |
| AC-7 | met | `test_a_background_redraw_waits_for_the_end_of_a_swipe` (passes) | `app.js:37` (`else if (swiping()) redrawSoon(300)`), `swipe.js:17` |

## Tests since QA

`git diff 90fb965 HEAD -- '*/tests/*' shared/tests`: only `nutrition_tracker/tests/test_ui.py`.

- Two `page.wait_for_function` strings became arrow functions (`"() => …"`) in `test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back` and `test_a_background_redraw_waits_for_the_end_of_a_swipe`. Same condition, same timeout; nothing weaker. The reason holds: a bare expression is `eval()`ed, which the app's CSP refuses; the Essensplaner's suite has the same convention with the same comment (`meal_planner/tests/test_ui.py:1224`).
- One test added: `test_a_render_under_way_during_a_swipe_keeps_the_drag` (recorded in `implementation.md`).

No assertion removed, no value loosened, no `skip`/`xfail`.

## Runs

Run in a separate worktree at `452adaa` (the shared checkout was switched to another branch by a parallel session during verification).

```
meal_planner:       not touched by this change, not run
nutrition_tracker:  pytest -q        444 passed, 106 deselected in 30.57s
                    pytest -q -m ui  1 failed, 99 passed, 450 deselected in 186.43s (Edge)
                                     failed: test_fresh_data_doesnt_take_the_filter_away_while_typing, the known
                                     flaky test of BUG-055; 3 reruns alone: 1 passed each
                    -m ui -k "swipe or follows_the_finger or tap_keys or short_right or background_redraw or render_under_way"
                                     10 passed, 90 deselected in 18.67s
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] Version bump and `CHANGELOG.md` section in each changed add-on: tracker 0.15.8 → 0.16.0 (minor), `## 0.16.0` at the top, English, German labels; Essensplaner unchanged
- [x] Shared files edited in `shared/` and synced: no shared file changed (`core.js` and `app.js` are the tracker's own)
- [x] Migration step and test, `REFERENCES`: not applicable (no schema change)
- [x] German UI and error texts („Löschen“, „Eintrag gelöscht“, „Rückgängig“); no new request fields or options
- [x] Frontend conventions: no URLs added, theme colours only (`--error-color`, `--text-primary-color`, `--card-background-color`), `icon('delete')`, no `confirm()`/`alert()`, layer markup through `html`, actions via `on()`, no inline handlers
- [x] Decision 0094 (links the feature folder), linked in `.docs/README.md`; `architecture.md` frontend paragraph updated; no backlog item existed; `DOCS.md` line next to „Eintrag antippen“; manual case NT-DIA-027

## Beyond the criteria

- `core.js` now wraps `ui.js`'s `on()` to keep actions by name and exports `runAction` (errors as a toast). All tracker views import `on` from `core.js`, so the wrapper sees every action. Recorded as a deviation.
- `swipe.js` follows a row through a render already under way (`MutationObserver` on `#app`, re-find by `data-swipe` + `data-id`). Not asked for, but it makes AC-4/AC-7 hold when a load finishes mid-drag; covered by the added test.
- A swipe within 400 ms after a horizontal drag also drops any other click on the page (`swipe.js:89,101-106`); harmless in practice.
- If the swipe action does nothing (the `state.selected` guard) or throws, the row stays shifted with the layer until the next render; in the guarded case the selection page's render replaces it right away.
- Security: no route, service or data change; delete and restore are the existing person-checked routes.
- Merge note: `main` has since gained 0092 and 0093 in `.docs/README.md` and a `store.js` change; the README line for 0094 and the tracker's version/changelog need an ordinary merge, no renumbering.
