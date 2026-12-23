# BUG-051 — The ingredients page keeps its own `recipeCount` beside the shared one

- **Add-on:** Essensplaner (internal)
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-012)
- **Test cases:** none yet

## What happens
Nothing a user sees: both functions give the same text („1 Rezept“, „5 Rezepte“). But `views/ingredients.js` defines its own `recipeCount` that shadows the one in the shared `js/format.js`, and since BUG-012 also a `recipesDative` („von 5 Rezepten“) that exists only there. A later change to the wording (or a third case form) has to be made in two places, and the dative form is not available to other views (e.g. `collections.js`, which builds similar „für … Rezepte“ texts).

## Steps to reproduce
n/a, internal (code duplication).

## Expected
One place for the recipe count texts: `recipeCount` (and, if kept, a dative form) in `format.js`, imported by `ingredients.js` like `bulk.js`, `collections.js`, `planner.js` and `shopping.js` do.

## Cause
`meal_planner/app/static/js/views/ingredients.js:57-58`:
```js
const recipeCount = (n) => (n === 1 ? '1 Rezept' : `${n} Rezepte`);
const recipesDative = (n) => (n === 1 ? '1 Rezept' : `${n} Rezepten`); // after "von"
```
duplicates `shared/app/static/js/format.js:66`:
```js
export const recipeCount = (n) => `${n} ${n === 1 ? 'Rezept' : 'Rezepte'}`;
```
(`recipesText` at `ingredients.js:20`, „in 1 Rezept“ / „in 5 Rezepten“, is the same dative with a preposition.)

## Fix idea
- Import `recipeCount` from `../format.js` in `ingredients.js` and delete the local one. Either keep `recipesDative` local or move it to `shared/app/static/js/format.js` (then `python tools/sync_shared.py`), and build `recipesText` from it.
- Tests: the existing UI tests of the ingredients page (`test_older_recipes_are_tidied_from_the_ingredients_page`, the BUG-012 dative check) cover the texts; if the dative moves to `format.js`, a table test in `meal_planner/tests/test_ui.py` via the `js` fixture.
- Release: none if only `ingredients.js` changes without a visible effect (internal); if `format.js` in `shared/` changes, it is shipped in both add-ons, so a patch bump of both.
