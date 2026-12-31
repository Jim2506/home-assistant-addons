# BUG-148 — Saving a photo for a recipe that is deleted meanwhile answers "saved" and leaves the picture behind

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-143 to BUG-145)
- **Test cases:** none yet

## What happens
`PUT api/recipes/{id}/photo` answers 200 with a `thumbnail` for a recipe that no longer exists. The file `thumbs/<id>.jpg` stays for good and goes into every HA backup.

## Steps to reproduce
Delete the recipe while its photo is being uploaded (wrap `routes.recipes.store_photo` and delete the recipe first).

## Expected
404 „Rezept nicht gefunden“ and no file.

## Cause
`set_photo` in `meal_planner/app/routes/recipes.py` checks the recipe before it reads the body. `store_photo` then writes the file outside a transaction, and its UPDATE matches no row. By the code, `import_and_store` in `meal_planner/app/jobs.py` has the same gap while it downloads the picture.

## Fix idea
In `store_photo`, one `tx(immediate=True)`: check the recipe (404), then `write_picture` and the UPDATE. In `import_and_store`, skip the picture when the recipe is gone. API test. Release: Essensplaner patch.
