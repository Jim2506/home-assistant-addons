# Implementation: „Eintragen“ shows what was entered recently in any meal

## Commits

- `2f62766` Merge branch 'main' into feature/0004-recently-entered-all-meals (feature 0003 had been merged into `main` at Ernährungstagebuch 0.16.0 with decision 0094; conflicts only in `.features/README.md` and the case counts of `.tests/README.md`)
- `4d92e1f` Feature 0004: implement „Eintragen“ shows what was entered recently in any meal (Ernährungstagebuch 0.17.0)

## Deviations from the analysis

- **Version 0.17.0** instead of 0.16.0, and decision **0095**: feature 0003 took 0.16.0 and 0094 on `main` first, as the analysis foresaw.
- None in behaviour; AC-1 to AC-6 as approved.

## Tests changed after QA

- `tests/test_ui.py::test_other_meals_and_plus_work_offline_from_the_copy`: after going online the test expected the status line „1 Änderung warten“ to disappear while the add dialog was still open. The app never redraws the page under an open dialog (`app.js` `redrawSoon`, review FE-8); the entry is sent, and the page catches up when the dialog closes. The test now clicks „Schließen“ before expecting the status line gone. The acceptance criterion (offline „+“ is queued and sent once online, at Abend) is unchanged and still checked through the API.

## Tests added beyond the plan

- `tests/test_recipes.py::test_recent_others_stay_full_when_a_recipe_among_them_is_no_longer_visible`: a recipe no longer visible among the latest ten of the other meals makes room for the next item (the refill loop in `recent()`).

## Notes for the verifier

- `app/routes/favorites.py`: `recent()` now runs one query (`LAST_ENTRIES`) twice, `slot=?` with `LIMIT 20` and `slot<>?` without limit; the second drops the keys of the slot's own rows and then takes items in chunks through `recent_items()` (the former inline code, unchanged) until 10 are visible.
- `app/static/js/views/add.js`: the empty-search branch; `others = []` default for an old phone copy; pick mode shows one „Kürzlich eingetragen“ with the products of both lists via `itemRow(p)` (no `again`, so no „+“, act `pickProduct` → `ctx.pick`). „+“ itself (`enterAgain`) is unchanged: it already used the dialog's slot.
- `screenshots/tracker-add.png` rewritten (it now shows the new section); the other screenshots were re-rendered with only pixel/date noise and left as they were.
- Docs: `.docs/decisions/0095-recent-from-other-meals.md`, `.docs/README.md`, `.docs/architecture.md` (`GET api/recent`), `.docs/nutrition-tracking.md`, `nutrition_tracker/DOCS.md`, `CHANGELOG.md`. No translations (no options), no backlog item.
- Runs: `pytest -q` 452 passed; `pytest -q -m ui` 108 passed; `ruff check .` clean; `python tools/sync_shared.py --check` clean.
