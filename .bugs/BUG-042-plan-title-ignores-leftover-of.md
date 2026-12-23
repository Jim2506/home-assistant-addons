# BUG-042 — `POST api/plan` with a `title` silently ignores `leftover_of` (and `servings`, `meal_prep`)

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code); only a hand-made request can send the combination, the app never does
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-004, the undo of removing a cook day)
- **Test cases:** none yet (closest: MP-PLAN-005 and MP-PLAN-030 in .tests/essensplaner/06-planner.md)

## What happens
A request `POST api/plan` with `title` (an entry without recipe, decision 0035) and `leftover_of` set answers 200 and creates a reminder entry without the leftover link; `leftover_of` is dropped without a word. The same is true for `servings` and `meal_prep` with a `title`. A request with `recipe_id` and `leftover_of` on several days is refused (400), so the two paths treat fields that don't apply differently.

No user can get there through the app: the plan form sends either `{days, title, meal}` or `{days, recipe_id, servings, meal_prep, meal}` (`static/js/plan-form.js:111-113`), and the undo of a delete sends `leftover_of` only for entries with a recipe (`static/js/views/planner.js:322-327`; an entry without recipe is never a cook day's leftover, since `check_cook_day` requires the same recipe).

## Steps to reproduce
1. Plan a recipe with meal prep on two days (or note any cook day's id `C`).
2. `POST api/plan` with `{"day": "<a later day>", "title": "Reste", "leftover_of": C}`.
3. `GET api/plan`: the new entry has `leftover_of: null`; the answer was 200.

## Expected
Fields that don't apply to an entry without recipe are refused with a German 400/422 (e.g. „Ein Eintrag ohne Rezept kann keine Reste eines Kochtags sein“), like other invalid combinations; or, at least, documented as ignored.

## Cause
`meal_planner/app/routes/plan.py:32-35` takes the title branch before looking at the other fields:
```python
if b.title is not None:  # a reminder without recipe: no servings, nothing to shop or to prep
    with tx() as c:
        ids = [plan.insert_plan(c, d, None, None, meal=b.meal, title=b.title) for d in days]
    return {"id": ids[0], "ids": ids}
```
`PlanIn` (`meal_planner/app/models.py:142-153`) accepts `title`, `servings`, `meal_prep` and `leftover_of` together.

## Fix idea
- In `add_plan`, with `b.title` set, refuse `leftover_of` (and arguably `servings`/`meal_prep`) with a German 400; or a `model_validator` on `PlanIn`. Check that the app's own requests still pass (they never send these with a title).
- Tests: `meal_planner/tests/test_api.py`, `POST api/plan` with `title` and `leftover_of` → 400 and no entry created; the plain title request still works (`test_plan_entry_without_recipe`).
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
