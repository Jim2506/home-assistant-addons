# BUG-164 — An import's picture replaces an own photo saved while it was loading

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-148)
- **Test cases:** none yet

## What happens
The imported recipe is already in the list while its picture downloads. A photo saved in that time answers 200 and is then overwritten.

## Steps to reproduce
Import a link whose picture loads slowly (wrap `importer.fetch_image`) and send `PUT api/recipes/{id}/photo` meanwhile. Afterwards `thumbs/<id>.jpg` holds the import's picture, and `thumbnail` has lost its `?v=`.

## Expected
The own photo stays.

## Cause
`import_and_store` in `meal_planner/app/jobs.py` updates `thumbnail` without checking whether one is set.

## Fix idea
`UPDATE … WHERE id=? AND thumbnail IS NULL`, and write the file only if a row matched. API test. Release: Essensplaner patch.
