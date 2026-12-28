# Implementation: „Woche füllen“ plans by portions, not one recipe per day

## Commits

- see `git log 99ff296..HEAD` on `feature/0002-fill-week-by-portions`; the implementation is the commit "Feature 0002: implement Reste-Tage in Woche füllen" after the QA commit f6209da.

## Deviations from the analysis

- `ideas.fill_week` returns `(ids, added, empty, leftover_days)` (the analysis named ids, empty and the number of Reste-Tage); `added`, the number of recipes cooked, comes from the function, so the route doesn't have to tell cook and leftover ids apart. No criterion changes.
- The sheet's first sentence reads „Plant die freien Tage ab heute, jeden Tag mit einer anderen Hauptzutat.“ as in the analysis's mock-up (it said „ein Rezept auf jeden freien Tag“, which no longer holds). The second sentence is as in AC-8; for a household of 1 it reads „als 1 Person isst“.
- The sheet now loads the household size with `household()` instead of reading `householdNow()`, so the text is right even when the planner was opened before the size was loaded.
- Not part of the feature: decision 0092 was missing from the index in `.docs/README.md`; added together with 0093.

## Tests changed after QA

None. (AC-4's wording was corrected at QA, before the QA commit; see request.md.)

## Notes for the verifier

- The algorithm is in `meal_planner/app/ideas.py` (`LEFTOVER_DAYS`, `fill_week`): the pool `surplus` holds `[cook id, recipe id, cook day, portions]`, filtered by age and emptiness at each free day; a Reste-Tag is chosen before a recipe is picked.
- Leftover entries are returned after all cook entries; undo deletes in that order (a cook day first turns its leftovers into ordinary entries, which are deleted next).
- `screenshots/fill-week.png` is rewritten by `pytest -m screenshots -k test_fill_week` (the sheet text).
- Runs: `pytest -q` 895 passed, 1 skipped; `pytest -q -m ui` 121 passed; `ruff check .` clean; `tools/sync_shared.py --check` clean.
