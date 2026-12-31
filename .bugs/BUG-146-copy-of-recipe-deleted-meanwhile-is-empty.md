# BUG-146 — Copying a shared recipe while its owner deletes it makes an empty copy

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-145)
- **Test cases:** none yet

## What happens
`POST api/recipes/{id}/copy` answers 200 with a recipe without ingredients and 0 kcal.

## Steps to reproduce
Ben shares a recipe, Anna copies it, and Ben deletes it right after her request has read it (wrap `routes.recipes.get_recipe`).

## Expected
404 „Rezept nicht gefunden“, or a complete copy.

## Cause
`copy_recipe` in `nutrition_tracker/app/routes/recipes.py` reads the recipe before its plain `tx()`; inside, `INSERT … SELECT` finds no items any more. Name and servings can be old in the same way.

## Fix idea
`tx(immediate=True)` with `get_recipe` inside. `copy_recipe_image` copies the file without `on_rollback`; add it. API test. Release: Ernährungstagebuch patch.
