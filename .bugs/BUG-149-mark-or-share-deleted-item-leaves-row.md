# BUG-149 — Marking or sharing something that is deleted at the same moment leaves a row pointing nowhere

- **Add-on:** Ernährungstagebuch
- **Severity:** low (nothing visible in the app)
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-143 to BUG-145)
- **Test cases:** none yet

## What happens
`PUT api/favorites/{id}`, `POST api/searched` and `PUT api/recipes/{id}/favorite` answer 200 for a product or recipe that is already gone. `PUT api/recipes/{id}/sharing` answers 404 but still stores the share. The rows stay in the database, and by the code `init_db()` logs them at every start.

## Steps to reproduce
Delete the product or recipe right after the route's check (wrap `routes.favorites.get_product`, `routes.recipes.get_recipe` or `other_persons`). `db.orphans()` then lists the rows.

## Expected
404 and no row.

## Cause
The check runs before the write, outside its transaction: `add_favorite` and `add_searched` in `nutrition_tracker/app/routes/favorites.py`, `add_recipe_favorite` and `share_recipe` in `nutrition_tracker/app/routes/recipes.py`.

## Fix idea
Check and write in one `tx(immediate=True)`, together with [BUG-146](BUG-146-copy-of-recipe-deleted-meanwhile-is-empty.md) in the same file. One API test over the four routes. Release: Ernährungstagebuch patch.
