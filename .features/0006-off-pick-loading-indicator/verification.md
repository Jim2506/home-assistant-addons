# Verification: A visible busy state on slow actions (Open Food Facts pick first)

**Result: passed** (2026-12-29, at `3fe614a`, second round)

The first round (at `da0f7dd`) failed on two points. Both are fixed in `1772370`, and `main` (`1e2a815`) is merged in (`1039e63`; `git merge-base --is-ancestor main HEAD` holds):

1. AC-2, screen readers inside a dialog: fixed (see AC-2).
2. Decision number clash with main's 0097: the record is now `.docs/decisions/0098-busy-state-on-slow-actions.md`, after main's 0097 row in `.docs/README.md`. The `CLAUDE.md` link points to 0098. `tools/next_number.py decision` now answers 0099.

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met | `nutrition_tracker/tests/test_ui.py::test_js_once_shows_the_busy_state_only_after_300_ms_and_clears_it` (passes) | `shared/app/static/js/ui.js:189-199` (a timer of `LOADING_MS`, cleared in `finally` before it fires) |
| AC-2 | met | the same test, plus the new `nutrition_tracker/tests/test_ui.py::test_the_busy_status_is_inside_the_open_dialog` (both pass) | `ui.js:204-235`. The attribute and spinner are set and the button is enabled again after success and after rejection. A second call returns `undefined`. The status region is now made once and put into the topmost open `dialog` each time it shows, or into `body` when no dialog is open (`ui.js:216-223`, the same rule as `toast()`), so it is no longer inert behind a modal sheet. It is emptied when the last busy element ends (`ui.js:234`). The new test checks that `#dlg [role=status].sr-only` reads „Lädt …“ during a held Open Food Facts pick and that no status text is left afterwards. |
| AC-3 | met | `test_js_a_busy_element_is_shown_at_full_opacity_with_a_visible_spinner`, `test_js_the_busy_spinner_turns_slowly_with_reduced_motion` (pass) | `shared/app/static/css/base.css:327-336` (`currentColor`, `button[aria-busy="true"]:disabled { opacity: 1 }`, the 2.4 s reduced-motion rule also applies to `.spinner.small`) |
| AC-4 | met | `nutrition_tracker/tests/test_ui.py::test_picking_an_open_food_facts_result_shows_that_it_loads`, `test_a_failed_open_food_facts_pick_leaves_the_row_usable` (pass) | `nutrition_tracker/app/static/js/views/add.js:248` (`pickOff` through `once()`), `ui.js:211` (the spinner goes at the end of a `.row`) |
| AC-5 | met | `meal_planner/tests/test_ui.py::test_saving_a_recipe_shows_that_it_works` (passes) | `meal_planner/app/static/js/views/recipe-editor.js:344` |
| AC-6 | met | `test_saving_a_product_shows_that_it_works` in both add-ons (pass) | `shared/app/static/js/product-form.js:352-368`. An offline error is thrown again, and `once()` enables the button again (FE-10). |
| AC-7 | met | `meal_planner/tests/test_ui.py::test_importing_shows_that_it_works`, `test_a_restore_shows_that_it_works_and_cannot_start_twice` in both add-ons (pass) | `meal_planner/app/static/js/views/import.js:70`, `meal_planner/app/static/js/views/collections.js:409`, `nutrition_tracker/app/static/js/views/profile.js:96` (`{ busy: label }`) |
| AC-8 | met | `tests/test_shared.py` in both add-ons, `sync_shared.py --check` (pass) | The new `base.css` rules use only `currentColor`, `transparent` and `var(--primary-color)`. |
| AC-9 | met | `test_the_clock_icon_marks_only_what_is_queued` in both `test_frontend.py`, plus the `*_shows_the_spinner` UI tests (pass) | `add.js:228,263`, `product-form.js:156,169,189,249`, `recipe-editor.js:223`, `collections.js:139,154,156`, and the rest as listed in round one. `icon('pending')` is left only in `ui.js:352` (the queue line), `shopping.js:62`, `diary.js:76` and `report.js:113,123`, which all mark queued items. |

## Tests since QA

`git diff f0ba603 HEAD -- '*/tests/*' shared/tests`: all the additions come from main's features 0004 and 0005 (merged in) and from this feature's new AC-2 test. `git diff main HEAD` on tests removes no line. Only two lines of the QA tests changed, both unchanged since round one and both recorded in `implementation.md`:

- `test_a_barcode_being_looked_up_shows_the_spinner` (tracker): `to_contain_text("Vollmilch")` on `#dlg` became `to_have_value("Vollmilch")` on `#pn`. The reason holds: the name is an input value, and `to_contain_text` doesn't read input values. The test is just as strict.
- `test_finding_times_and_nutrition_shows_the_spinner` (Essensplaner): the „Kaputt“ toast check became "the recipe is drawn again, with no spinner". This is weaker, but the reason holds. The toast is lost by an older bug (BUG-079, filed on this branch), and the test's AC-9 check is unchanged.

The new test `test_the_busy_status_is_inside_the_open_dialog` adds coverage and weakens nothing.

## Runs

```
meal_planner:       pytest -q        896 passed, 1 skipped, 146 deselected in 38.36s
                    pytest -q -m ui  133 passed, 910 deselected in 186.35s (0:03:06)
nutrition_tracker:  pytest -q        463 passed, 133 deselected in 22.91s
                    pytest -q -m ui  127 passed, 469 deselected in 204.57s (0:03:24)
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  29 shared files, the same in both add-ons
```

## Release checklist

- [x] Version bump and `CHANGELOG.md` section in each changed add-on: Essensplaner 0.43.1 → 0.43.2 and Ernährungstagebuch 0.18.0 → 0.18.1. Both are patch releases (the user's decision), and both add-ons are bumped because shipped shared files changed. The sections are in English with German labels. „Screen readers hear „Lädt …““ is true now.
- [x] Shared files edited in `shared/` and synced (`ui.js`, `base.css`, `product-form.js`)
- [x] Migration step and test, `REFERENCES`: not applicable, because the schema doesn't change
- [x] German UI and error texts. There are no new request fields, options or translations.
- [x] Frontend conventions: markup goes through `html`, or `createElement` for constant elements. There are no colours, emojis, `confirm()` or inline handlers, and the URLs stay relative.
- [x] Decision record `0098` links the feature folder and is listed in `.docs/README.md`. `architecture.md` needs no change (frontend only). There is no backlog item, and `DOCS.md` needs no change. The manual cases X-UI-023 and NT-ADD-032 are added.

## Beyond the criteria

- One convention line in `CLAUDE.md` (requests go through `once()`, `spinner()` marks what is in progress, the clock marks what is queued). It fits and links 0098.
- Feature 0007 is filed as `proposed`, and BUG-078 and BUG-079 are filed.
- `implementation.md` "Deviations" still says the status region is "added to `body`". Its section "Fixes after the first verification" corrects this, so it is not a failure.
- Note for the manual check (X-UI-023 / NT-ADD-032): the region is moved into the dialog and filled in the same tick. Some screen readers announce a live region only when it changes after it is already in the tree, so the first „Lädt …“ in a newly opened sheet may not be read out. A browser test can't check this, so it needs a check with a real screen reader. It is not a failure, because the analysis asked for a `role="status"` region that reads „Lädt …“, and that is what the code does.
- `readShots` and `tidyIngredients` still disable their buttons by hand, without `aria-busy`. They show a waiting text with the spinner, and the analysis left them out.
- Security: there are no route, schema or input changes, and no user data goes into markup.
