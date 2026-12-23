# BUG-052 — UI test `test_older_recipes_are_tidied_from_the_ingredients_page` is flaky

- **Add-on:** Essensplaner (test; with a small code cause)
- **Severity:** low
- **Status:** open (confirmed in code; the failing step was not captured)
- **Found:** 2026-12-23, during `/bugfix` (full `pytest -m ui` runs while checking fixes)
- **Test cases:** MP-ING-013 in .tests/essensplaner/05-ingredients-and-cleanup.md

## What happens
`meal_planner/tests/test_ui.py::test_older_recipes_are_tidied_from_the_ingredients_page` failed in 2 of 5 full `pytest -m ui` runs on 2026-12-23 (one while other UI suites ran in parallel, one alone), never when run alone or with only the tidy tests (re-checked: 4 of 4 single runs passed, each in about 5.7 s, i.e. through the 3 s poll). The exact failing step was not captured.

Likely cause (from the code): a race between the bulk tidy thread and the answer of `POST api/tidy`. The test stubs `importer.tidy_ingredients`, so the run over the two recipes takes only milliseconds. The route starts the thread and then reads the status for its answer. When the thread has already finished both recipes by then (more likely on a loaded machine, when the request thread is descheduled after `thread.start()`), the answer says `running: false, missing: 0`. The frontend shows the result toast only on a change from running to not running, comparing with the state *before* the POST (`running: false`), so it shows no toast and doesn't re-render: `#tidy` is emptied, but „2 Rezepte aufgeräumt, 2 Zutaten geändert.“ never appears and the test fails at line 2196 (10 s timeout); the ingredient list would also still show „Knoblauchzehen“.

The same can happen in real use when a run ends before the answer, e.g. one recipe whose Claude call fails at once (no credit): no result toast. With real Claude calls (seconds each) this is rare.

Also known flaky UI tests (failing now and then in full runs, not analysed here):
- `meal_planner/tests/test_ui.py::test_offline_changes_are_queued_and_synced` (MP-SHOP-023, X-UI-011)
- `nutrition_tracker/tests/test_ui.py::test_fresh_data_doesnt_take_the_filter_away_while_typing` (NT-PROD-002, NT-OFF-025)
- `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_waits_while_open_food_facts_is_busy_or_failing`: failed once on 2026-12-23 in a full `-m ui` run while other suites ran in parallel (BUG-043's fixer); passed alone twice and in the next full run.

## Steps to reproduce
1. Run `pytest -m ui` in `meal_planner/` a few times, ideally with other load on the machine (e.g. the tracker's UI suite in parallel).
2. Deterministic: in the test, make `Tidier.start` join its thread before returning (or patch `state.tidier.status` in the route to be read after the run), then start the tidy run: no toast.

## Expected
The result toast shows whether the run ends before or after the start's answer; the test passes every time.

## Cause
`meal_planner/app/routes/cleanup.py:29-36` answers with the status read after the thread started:
```python
state.tidier.start(batch=bool(b and b.batch))
return state.tidier.status()
```
`meal_planner/app/static/js/views/ingredients.js:74-90` (`refreshTidy`) toasts only when the previous state was running:
```js
const was = tidying;
...
if (tidying.running || tidying.batch) tidyPoll = setTimeout(refreshTidy, pollAfter(tidying, TIDY_POLL_MS));
else if (was.running || was.batch) {
```
For a start, `was` is the state from loading the page (not running).

## Fix idea
- In `refreshTidy`, treat a start like a running state: `else if (start || was.running || was.batch)`, and toast when the answer shows a finished run (`tidying.done + tidying.failed > 0`); a batch start returns `batch` and is not affected. Alternatively the route returns the status snapshot taken inside `Tidier.start()` (always `running: true` when ids were found).
- Tests: `meal_planner/tests/test_ui.py`, a variant of the test where `Tidier.start` waits for the thread before returning (monkeypatch) → the toast still shows; then the existing test is stable. The two other flaky tests need their own look.
- Release: patch bump of the Essensplaner with a CHANGELOG entry (the toast fix is shipped); none if only the test changes.
