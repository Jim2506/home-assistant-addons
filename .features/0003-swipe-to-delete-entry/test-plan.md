# Test plan: Swipe left on a diary entry to delete it

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

All browser tests run in a phone context with a touch screen (`touch` fixture: 390 px, `has_touch=True`) and synthesize `touchstart`, ten `touchmove`s and `touchend` on the row's text (`SWIPE_ROW`), as the Essensplaner's Kochmodus swipe test does. Test data: Haferflocken 370 kcal/100 g, Frühstück 50 g (185 kcal) at 08:00 and 80 g (296 kcal) at 08:30, 481 kcal on the day. A row is 358 px wide, so 40 % is about 143 px: 200 px left is a full swipe, 100 px left (over 60 px, under 40 %) is too short.

## Cases

| AC | Case | Kind | File | Test |
|---|---|---|---|---|
| AC-1 | 200 px left (dy 10): the 80 g row is gone, „185 kcal gegessen“, Frühstück sum 185 kcal, `DELETE api/entries/{id}` sent, server keeps only the other entry | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_a_full_left_swipe_deletes_the_entry_at_once` |
| AC-1 | a `click` right after the drag (as some browsers send) opens no sheet; no question either | UI | same | `test_a_full_left_swipe_deletes_the_entry_at_once` |
| AC-1, AC-5 | entry rows carry `data-swipe` with an action registered via `on()`; no other file and not `parkedRow` has `data-swipe`; `js/swipe.js` exists | static | `nutrition_tracker/tests/test_frontend.py` | `test_diary_entries_swipe_with_a_registered_action` |
| AC-2 | snackbar „Eintrag gelöscht“; „Rückgängig“ sends `entries/bulk` `{"action": "restore", "ids": [id]}`, the row is back in Frühstück at 08:30, 481 kcal, server values (day, slot, time, grams, kcal, macros, product) unchanged, same id | UI | `test_ui.py` | `test_a_swipe_delete_can_be_undone` |
| AC-3 | 100 px left + click, 200 px right, diagonal (dx −200, dy 120: `|dy| ≥ |dx|/2`), vertical (dy 200): 2 rows, 481 kcal, no sheet, server unchanged; then a full swipe on the same row deletes (control) | UI | `test_ui.py` | `test_short_right_and_vertical_drags_delete_and_open_nothing` |
| AC-3 | rows leave vertical scrolling to the browser: computed `touch-action: pan-y` | UI | same | same |
| AC-4 | at rest nothing red at the row's right end; 100 px left without release: the row's text moved ≥ 60 px left, the point 30 px inside the list's right edge shows the theme's `--error-color` and „Löschen“ (element or `::before`/`::after`); on release it returns to its place (±1 px), nothing red, 2 rows | UI | `test_ui.py` | `test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back` |
| AC-5 | tap, Enter and Space on the focused row open the sheet with „Löschen“ | UI | `test_ui.py` | `test_tap_keys_and_selection_stay_and_no_swipe_in_selection_mode_or_under_a_sheet` |
| AC-5 | in „Auswählen“ mode a swipe deletes nothing (bar still „Einträge antippen“) | UI | same | same |
| AC-5 | with the add sheet (`#dlg`) open, and with a question (`#ask`, `ask('Wirklich?')`) open, a swipe deletes nothing; afterwards a swipe deletes (control) | UI | same | same |
| AC-5 | selection bar delete unchanged | UI | `test_ui.py` | existing `test_edit_mode_moves_and_deletes_several` |
| AC-5 | the waiting offline-barcode row („Unbekanntes Produkt“) stays after a full swipe (still 1 waiting change); an entry next to it goes | UI | `test_ui.py` | `test_a_waiting_offline_barcode_row_is_not_swiped_away` |
| AC-6 | offline: gone at once, „185 kcal gegessen“, status „Offline … (1 Änderung warten)“, server still 2; online: sent, server keeps the other entry | UI | `test_ui.py` | `test_a_swipe_delete_offline_waits_and_is_sent_later` |
| AC-6 | offline swipe, „Rückgängig“ while still offline: back on the phone at once; once online the server has it | UI | same | same |
| AC-6 | offline swipe, sent once online, then „Rückgängig“: back on the server | UI | `test_ui.py` | `test_a_swipe_delete_offline_can_be_undone_after_it_was_sent` |
| AC-7 | mid-swipe a sync (`visibilitychange`) with a new entry from another device: the row under the finger is still the same element after 800 ms; after the touch ends the page is redrawn and shows 2 entries | UI | `test_ui.py` | `test_a_background_redraw_waits_for_the_end_of_a_swipe` |
| AC-1–AC-6 | real phone: Companion app on Android (gesture navigation) and iOS, real scrolling, edge back gesture, dark theme, reduced motion, feel | manual | `.tests/ernaehrungstagebuch/03-diary.md` | NT-DIA-027 |

Not applicable (frontend only, as the analysis says): migration, backup and restore, API and per-person checks (the delete and restore are the existing person-checked routes, covered by `test_api.py::test_delete_and_restore` and `test_diary_is_private`), the Essensplaner link, German number formats beyond the kcal sums above.

Not tested on its own: the 60 px minimum of AC-1. On the 390 px phone a row is 358 px wide, so 40 % (143 px) always decides; 60 px would only matter for rows under 150 px.

## Existing tests changed

None. New helpers and the `touch` fixture are added to `test_ui.py` next to the new tests; `.tests/README.md` counts updated for NT-DIA-027.

## Manual checks

- NT-DIA-027 in `.tests/ernaehrungstagebuch/03-diary.md`: the gesture on a real phone (Companion app on Android with gesture navigation and on iOS, the phone's browser): real scrolling started on a row, diagonal scrolling, swipes near the screen edges versus the system back gesture, the layer in light and dark HA themes, „Bewegung reduzieren“ (no slide animation), and no accidental deletes while scrolling.

## Expected failures before the implementation

```
nutrition_tracker, python -m pytest -q tests/test_frontend.py -k swipe
FAILED test_diary_entries_swipe_with_a_registered_action - AssertionError: no data-swipe on the diary's entry rows

nutrition_tracker, python -m pytest -q -m ui tests/test_ui.py -k "swipe or follows_the_finger or tap_keys or short_right or background_redraw"
FAILED test_a_full_left_swipe_deletes_the_entry_at_once - TimeoutError: expect_request 5000 ms (no DELETE sent)
FAILED test_a_swipe_delete_can_be_undone - Locator expected to have count '1' (the swipe deleted nothing)
FAILED test_short_right_and_vertical_drags_delete_and_open_nothing - assert '' == 'pan-y' (no touch-action on the rows)
FAILED test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back - AssertionError: (89, 89) (the row does not move)
FAILED test_tap_keys_and_selection_stay_and_no_swipe_in_selection_mode_or_under_a_sheet - count '1' at the final control swipe (tap/keys/selection/sheet parts pass)
FAILED test_a_waiting_offline_barcode_row_is_not_swiped_away - Locator expected to have count '0' (the entry swipe deleted nothing)
FAILED test_a_swipe_delete_offline_waits_and_is_sent_later - Locator expected to have count '1'
FAILED test_a_swipe_delete_offline_can_be_undone_after_it_was_sent - expected '1 Änderung warten', no status line
FAILED test_a_background_redraw_waits_for_the_end_of_a_swipe - AssertionError: the row was replaced mid-swipe
```

Existing tests: 441 passed (default suite of the tracker; only the new static test fails). UI tests: run (Edge), the 9 new ones fail as above; the existing UI suite was not rerun in full (only tests were added). `ruff check .`: clean.
