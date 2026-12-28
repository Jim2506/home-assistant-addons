# Implementation: Swipe left on a diary entry to delete it

## Commits

- see `git log 9f64fb8..HEAD`: "Feature 0003: implement swipe left on a diary entry to delete it (Ernährungstagebuch 0.16.0)" and the status commit.

## Deviations from the analysis

- **How swipe.js runs an action by name.** `ui.js`'s action map is private, and the analysis kept the shared files unchanged. Instead of a shared change, the tracker's `core.js` now exports its own `on()`, which registers with `ui.js` as before and also keeps the action by name, plus `runAction(name, el, event)` (errors shown as a toast like `ui.js`'s dispatch). `app.js` installs `swipe.js` with `runAction` and the constant markup of the layer. `swipe.js` still has no tracker imports.
- **The delete layer is a real element** (`.swipe-under`, appended to the `.list` while dragging, removed after the slide back), not `::before`; the row gets `.swiping` (opaque, above the layer). `.slot .list` is `position: relative`.
- **A render already under way follows the drag** (not in the analysis): AC-7 only holds back the background redraw that starts *during* a swipe; a render that started before the touch (page load, sync) still replaced the row mid-drag, and the drag was lost (found by the AC-4 test). `swipe.js` watches `#app` (`MutationObserver`, childList) and on touchmove/touchend re-finds the same row (same `data-swipe` and `data-id`), restoring the offset and the layer; if the row is gone it lets go.
- **A swipe while „Auswählen“ is set is ignored in the handler** (`state.selected != null`): tapping „Auswählen“ sets the state at once, but its page may still be loading, so the old swipeable rows are briefly under the finger (found by the AC-5 test). This is the AC-5 rule ("in „Auswählen“ mode a swipe deletes nothing"), made to hold during that render.
- No other change to the criteria.

## Tests changed after QA

- `test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back` and `test_a_background_redraw_waits_for_the_end_of_a_swipe`: the string given to `page.wait_for_function` became an arrow function (`"() => …"`). A bare expression is `eval()`ed by Playwright, which the app's CSP (`script-src 'self'`) refuses (EvalError), so neither test could pass against any implementation. Same convention as `meal_planner/tests/test_ui.py:1224`. What they check is unchanged.

## Tests added beyond the plan

- `test_a_render_under_way_during_a_swipe_keeps_the_drag` (tracker `tests/test_ui.py`, `-m ui`): a render forced mid-drag replaces the row; the new row keeps the offset and the delete layer, slides back when released short, and a full swipe then still deletes.

## Notes for the verifier

- Files: `nutrition_tracker/app/static/js/swipe.js` (new), `core.js` (`on`, `runAction`), `app.js` (install, redraw waits while `swiping()`), `views/diary.js` (`data-swipe`, `swipeDeleteEntry`), `views/entry-form.js` (`deleteEntryWithUndo`), `css/app.css`.
- Full `-m ui` run: everything passed except `test_fresh_data_doesnt_take_the_filter_away_while_typing` once, the known flaky test of BUG-055; it passed three reruns alone.
- Decision 0094 (0093 is taken by feature 0002 on its branch). `.docs/README.md` on `main` has no line for 0092; left as is, to avoid a clash with that branch.
