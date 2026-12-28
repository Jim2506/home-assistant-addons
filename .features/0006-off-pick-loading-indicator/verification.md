# Verification: A visible busy state on slow actions (Open Food Facts pick first)

**Result: failed** (2026-12-29, at `da0f7dd`)

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `nutrition_tracker/tests/test_ui.py::test_js_once_shows_the_busy_state_only_after_300_ms_and_clears_it` (passes) | `shared/app/static/js/ui.js:188-200` (timer of `LOADING_MS`, cleared in `finally` before it fires) |
| AC-2 | partly met | same test (passes) | `ui.js:204-231`. Attribute, spinner, re-enabling on success and on rejection, and the `undefined` second call all work. The `role="status"` region is appended to `document.body` (`ui.js:216-219`), though. While a modal `<dialog>` is open, everything outside it is inert, which `ui.js:151-152` says itself. Every listed slow action runs inside such a dialog (the Open Food Facts pick in „Eintragen“, product and recipe „Speichern“, „Importieren“, the restore), so the region is not in the accessibility tree and screen readers don't hear „Lädt …“. I checked this in Edge: with `showModal()` open, CDP `Accessibility.getFullAXTree` has no `status` node, and without a dialog it has one. The test runs `once()` with no dialog open, so it passes. The analysis promise "Screen readers (0058) … writes „Lädt …“ into a visually hidden live region" and both changelog lines "Screen readers hear „Lädt …“" are not true where it matters. |
| AC-3 | met | `test_js_a_busy_element_is_shown_at_full_opacity_with_a_visible_spinner`, `test_js_the_busy_spinner_turns_slowly_with_reduced_motion` (pass) | `shared/app/static/css/base.css:329-334` (`currentColor`, `button[aria-busy="true"]:disabled { opacity: 1 }`), `base.css:336` (2.4 s applies to `.spinner.small`) |
| AC-4 | met | `nutrition_tracker/tests/test_ui.py::test_picking_an_open_food_facts_result_shows_that_it_loads`, `test_a_failed_open_food_facts_pick_leaves_the_row_usable` (pass) | `nutrition_tracker/app/static/js/views/add.js:234,248` (`button.row` through `once()`), `ui.js:210` (spinner at the row's end) |
| AC-5 | met | `meal_planner/tests/test_ui.py::test_saving_a_recipe_shows_that_it_works` (passes) | `meal_planner/app/static/js/views/recipe-editor.js:344-364` |
| AC-6 | met | `test_saving_a_product_shows_that_it_works` in both add-ons (pass) | `shared/app/static/js/product-form.js:352-368`. An offline error is re-thrown and `once()` re-enables the button, as before (FE-10). |
| AC-7 | met | `meal_planner/tests/test_ui.py::test_importing_shows_that_it_works`, `test_a_restore_shows_that_it_works_and_cannot_start_twice` in both add-ons (pass) | `meal_planner/app/static/js/views/import.js:70-85`, `meal_planner/app/static/js/views/collections.js:409-420`, `nutrition_tracker/app/static/js/views/profile.js:96-110` (`{ busy: el.closest('label') }`) |
| AC-8 | met | `tests/test_shared.py` in both add-ons, `sync_shared.py --check` (pass) | The new `base.css` rules use `currentColor`, `transparent` and `var(--primary-color)` only |
| AC-9 | met | `test_the_clock_icon_marks_only_what_is_queued` in both `test_frontend.py`, plus the `*_shows_the_spinner` UI tests (pass) | `add.js:228,263`, `product-form.js:156,169,189,249`, `recipe-editor.js:223`, `recipe.js:154`, `collections.js:139,154,156`, `ingredients.js:61,65`. `icon('pending')` is left only in `ui.js` (queue line), `shopping.js`, `diary.js` and `report.js`. |

## Tests since QA

`git diff f0ba603 e3fd8a2 -- '*/tests/*' shared/tests` (before the merge of main; the later diff also has main's feature 0005 tests) shows two changed lines, both recorded in `implementation.md`:

- `nutrition_tracker/tests/test_ui.py::test_a_barcode_being_looked_up_shows_the_spinner`: `to_contain_text("Vollmilch")` on `#dlg` became `to_have_value("Vollmilch")` on `#pn`. The reason holds: the name is an input value, which `to_contain_text` doesn't read. The test is just as strict.
- `meal_planner/tests/test_ui.py::test_finding_times_and_nutrition_shows_the_spinner`: the toast check „Kaputt“ became "the recipe is drawn again, no spinner". This test is weaker, but the reason holds: the toast is lost by a separate, older bug, filed as BUG-079 on this branch. That bug is not part of this feature, and the test's AC-9 check is unchanged.

## Runs

```
meal_planner:       pytest -q        896 passed, 1 skipped, 146 deselected in 30.21s
                    pytest -q -m ui  133 passed, 910 deselected in 180.71s
nutrition_tracker:  pytest -q        463 passed, 132 deselected in 22.58s
                    pytest -q -m ui  126 passed, 469 deselected in 203.54s
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] Version bump and `CHANGELOG.md` section in each changed add-on: Essensplaner 0.43.1 → 0.43.2 and Ernährungstagebuch 0.18.0 → 0.18.1, both patch releases (the user's decision); both add-ons are bumped because the shared files changed. Both sections are in English with German labels. Both claim "Screen readers hear „Lädt …“", which is not true inside a dialog (AC-2).
- [x] Shared files edited in `shared/` and synced (`ui.js`, `base.css`, `product-form.js`)
- [x] Migration step and test, `REFERENCES`: not applicable, no schema change
- [x] German UI and error texts; no new request fields, options or translations
- [x] Frontend conventions: markup through `html`, or `createElement` for constant elements; no colours, emojis, `confirm()` or inline handlers
- [ ] Decision record: `.docs/decisions/0097-busy-state-on-slow-actions.md` links the feature folder and is listed in `.docs/README.md`, but its **number clashes with main**. `main` (commit `1e2a815`, after the merge `da0f7dd` took in `729550e`) already has `.docs/decisions/0097-own-worktree-per-session.md` and its own README row 0097. `architecture.md` doesn't need a change (frontend only). There is no backlog item, and `DOCS.md` doesn't need a change. CLAUDE.md gets one convention line, which links 0097. Manual cases X-UI-023 and NT-ADD-032 were added.

## Beyond the criteria

- One convention line in `CLAUDE.md` (requests through `once()`, `spinner()` for in progress, the clock for queued). It fits, but it links the clashing decision number.
- Feature 0007 is filed as `proposed`, and BUG-078 and BUG-079 are filed (BUG-079 was checked: `toast()` moves `#toast` into the open dialog, `ui.js:159`).
- `estimateFood` and `fillFacts` swap their icon by hand, as `implementation.md` says. `readShots` and `tidyIngredients` still disable by hand and get no `aria-busy`. That is fine: they show a waiting text, and the analysis left them out.
- Security: no route, schema or input changes, and nothing from users goes into markup.
- A screen reader promise from "Where it fits" is not kept inside dialogs (see AC-2).

## To fix

1. Make „Lädt …“ reach screen readers while a modal dialog is open. In `showBusy()`, put the status region into the topmost open dialog, as `toast()` does: `([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(busyStatus)` on each show, not only when it is first made. Then add a UI test that checks the region is inside the open dialog during a slow Open Food Facts pick (for example `#dlg [role=status]` reads „Lädt …“). Edit it in `shared/`, then sync.
2. Renumber the decision record to the next free number (0098; confirm with `python tools/next_number.py` once `main` is merged in). Change the file name and title, the `.docs/README.md` row (after main's 0097), the `CLAUDE.md` link and the mentions in `implementation.md`. Merge `main` (`1e2a815`) into the branch again so that the clash is resolved here, not on `main`.
