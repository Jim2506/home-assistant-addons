# BUG-053 — Missing tests for four fixed bugs (BUG-009, BUG-021, BUG-025, BUG-015/016)

- **Add-on:** both (Essensplaner: a; Ernährungstagebuch: b, c, d)
- **Severity:** low
- **Status:** open (confirmed in code: the tests don't exist)
- **Found:** 2026-12-23, during `/bugfix` (checking the fixes before the 0.42.5 / 0.15.5 release)
- **Test cases:** (a) MP-IMP-011 (.tests/essensplaner/01-import.md), MP-REC-011 (.tests/essensplaner/02-recipes.md); (b) NT-REC-001, NT-REC-002 (.tests/ernaehrungstagebuch/06-recipes.md); (c) NT-PER-006 (.tests/ernaehrungstagebuch/01-persons-and-privacy.md), X-SEC-014 (.tests/cross-cutting/03-security.md); (d) NT-BODY-011 (.tests/ernaehrungstagebuch/08-body-and-report.md)

## What happens
The fixes work, but parts of them have no automated test, so a regression would go unnoticed:

a. **Essensplaner, recipe source without scheme (BUG-009).** `RecipeIn.source_url` completes „www.example.com/a“ to `https://www.example.com/a` through `http_link`. Only the import's `url` is tested with a link without scheme (`tests/test_api.py:76-77`); saving a recipe (`POST`/`PUT api/recipes`) with such a „Quelle“ is not. The tests only check that `javascript:` is refused (`test_api.py:480`).

b. **Ernährungstagebuch, recipe sheet with grams (BUG-021).** `test_ui.py::test_a_recipe_of_only_items_without_product_shows_no_grams` (`tests/test_ui.py:1228-1243`) checks the text *without* any weight. No test checks the sheet's text *with* grams: „pro Portion (330 g)“ and „zusammen 1500 g (fertig gewogen) und … kcal.“ (`app/static/js/views/recipes.js:76-77`). The only „Portion (330 g)“ check (`test_ui.py:458`) is a diary row, not the sheet.

c. **Ernährungstagebuch, Essensplaner pictures without a person (BUG-025).** `GET planner/thumbs/{name}` (`app/routes/planner.py:29`) gets the person check only through the router dependency (`app/main.py:88-90`). `tests/test_security.py::test_every_browser_route_asks_who_is_asking` (`test_security.py:73-86`) walks only paths starting with `/api/`, and `test_inside_home_assistant_a_request_without_user_is_refused_everywhere` (`:61-71`) doesn't list it; so a request without HA user headers to `planner/thumbs/…` inside HA is untested (the same holds for `thumbs/r{rid}.jpg`, which takes `Person` itself).

d. **Ernährungstagebuch, undo of a move onto a day with a value (BUG-015/016).** The UI tests cover undo of a move onto an *empty* day (`test_ui.py:641`) and onto a day with a value *outside* the shown period, online and offline (`test_ui.py:657`, `:679`). The common case of NT-BODY-011, moving onto a day *inside* the shown period that already has a value (both rows visible, two become one) and undoing it, is not tested.

## Steps to reproduce
n/a, a missing test.

## Expected
A test for each case, failing if the fix were reverted.

## Cause
Test gaps; the code paths:
- a. `meal_planner/app/models.py:122`: `http_only = field_validator("source_url")(classmethod(lambda cls, v: http_link(v)))`.
- b. `nutrition_tracker/app/static/js/views/recipes.js:76-77`: `pro Portion${r.portion_grams ? ` (${num(r.portion_grams)} g)` : ''}` and `zusammen ${r.grams ? `${num(r.grams)} g${r.total_grams ? ' (fertig gewogen)' : ''} und ` : ''}`.
- c. `nutrition_tracker/tests/test_security.py:79`: `if not path.startswith("/api/") or path == "/api/health" or path.startswith("/api/link/"): continue`.
- d. `nutrition_tracker/app/static/js/views/report.js:149-166` (`saveMeasure`): the undo restores `sent.was` on the target day and `from.value` on the old day.

## Fix idea
- a. `meal_planner/tests/test_api.py`: `POST api/recipes` with `source_url=" www.example.com/a "` stores `https://www.example.com/a`; `PUT` the same.
- b. `nutrition_tracker/tests/test_ui.py`: a recipe of products (e.g. 1500 g, 5 portions, `total_grams` 1500) → the sheet shows „pro Portion (300 g)“ and „zusammen 1500 g (fertig gewogen) und … kcal.“; one without `total_grams` shows „zusammen … g und“ without „(fertig gewogen)“.
- c. `nutrition_tracker/tests/test_security.py`: in the `in_ha` test, without user headers `GET /planner/thumbs/7.jpg` and `GET /thumbs/r1.jpg` answer 403; or extend the openapi walk to every non-static route except `api/health` and `api/link/…`.
- d. `nutrition_tracker/tests/test_ui.py`: weight 86 on day A (5 days ago) and 85 on day B (3 days ago), move A onto B → one row with 86 on B; „Rückgängig“ → A 86 and B 85 again (rows and `api/report`).
- Release: none (tests only).
