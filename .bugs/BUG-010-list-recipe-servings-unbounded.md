# BUG-010 — `ListRecipeIn.servings` has no upper bound

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** none

## What happens
`POST api/shopping/recipes` accepts any number of servings, while every other servings field stops at 100. A script or a mistyped request can put a recipe on the list for 1 000 000 servings: absurd amounts on the list and in the HA to-do list; a number beyond SQLite's 64-bit integer range would fail with a 500. The UI itself doesn't send such values.

## Steps to reproduce
1. `POST api/shopping/recipes` with `{"recipe_id": 1, "servings": 1000000}`.
2. Open the Einkaufsliste.

## Expected
422 „Ungültige Eingabe: Portionen“, like `PUT api/shopping/recipes/{lid}` with 101.

## Cause
`meal_planner/app/models.py:191-197`:
```python
class ListRecipeIn(BaseModel):
    plan_id: int | None = None
    recipe_id: int | None = None
    servings: int | None = Field(None, ge=1)
```
Compare `ListServingsIn.servings` (`models.py:186`, `le=100`) and the plan models (`models.py:142, 153, 163`). `RestoreRecipeIn.servings` (`models.py:227`) allows `le=1000`, which is fine for restoring.

## Fix idea
`servings: int | None = Field(None, ge=1, le=100)`.
- Test in `meal_planner/tests/test_api.py`: 101 servings answers 422 „Ungültige Eingabe: Portionen“, 100 works.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
