# BUG-151 — Removing a recipe's photo while another device saves a new one deletes the new picture

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-148)
- **Test cases:** none yet

## What happens
The recipe keeps its `thumbnail`, but the file is gone, so the picture is broken.

## Steps to reproduce
A recipe has a photo. Let a `PUT api/recipes/{id}/photo` run between the UPDATE and the `os.remove` of `DELETE api/recipes/{id}/photo` (wrap `routes.recipes.os.remove`). Both answer 200, but `thumbs/<id>.jpg` doesn't exist.

## Expected
Either the new photo with its file, or no photo and no `thumbnail`.

## Cause
`del_photo` in `meal_planner/app/routes/recipes.py` sets `thumbnail=NULL` in its own transaction and removes the file afterwards, without the write lock.

## Fix idea
One `tx(immediate=True)` with the check (404), the UPDATE and the removal of the file, as `drop_recipe_image` does in the Ernährungstagebuch. API test. Release: Essensplaner patch.
