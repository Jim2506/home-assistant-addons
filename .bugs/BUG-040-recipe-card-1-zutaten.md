# BUG-040 — A recipe card with one ingredient reads „1 Zutaten“

- **Add-on:** Essensplaner (see "Also" for one case in the Ernährungstagebuch)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.42.6 / Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the singular fixes of BUG-012 and BUG-013)
- **Test cases:** MP-REC-001 (in .tests/essensplaner/02-recipes.md) checks the card line „4 Portionen · 8 Zutaten · <Gesamtzeit>“ with several ingredients only

## What happens
In a collection, „Alle Rezepte“ or the search, the card of a recipe with exactly one ingredient reads e.g. „2 Portionen · 1 Zutaten · 10 Min“. Other places already use the singular („1 Zutat weggelassen“ on the shopping list, „1 Zutat geändert“ after tidying).

## Steps to reproduce
1. Create a recipe with one ingredient (e.g. pasted text, or the editor).
2. Open its collection with the default sort.

## Expected
„1 Zutat“; „n Zutaten“ from 2 on (and for 0, „0 Zutaten“).

## Cause
`meal_planner/app/static/js/views/collections.js:292` (`recipeCard`):
```js
`${portions(r.servings)} · ${r.ingredients.length} Zutaten${…}`
```
Compare `views/shopping.js:68` (`r.excluded.length === 1 ? '1 Zutat' : …`) and `bulk.js:33`.

## Also
A sweep of `meal_planner/app/static/js` and `nutrition_tracker/app/static/js` for a count followed by a plural noun found one more without singular handling:
- `nutrition_tracker/app/static/js/views/diary.js:255`, „Von einem anderen Tag kopieren“, option „Ganzer Tag“: `${source.entries.length} Einträge, … kcal` reads „1 Einträge, 450 kcal“ when the source day has one entry (NT-DIA-017/018 in .tests/ernaehrungstagebuch/03-diary.md use days with several entries).

All other counts checked handle the singular or can't be 1: `bulk.js:33,59`, `plan-form.js:121`, `views/collections.js:139` and the `recipeCount` helpers, `views/import.js:21`, `views/ingredients.js:20,57,58,95,202`, `views/planner.js:39`, `views/recipe-editor.js:228`, `views/shopping.js:68,203`, the tracker's `views/entry-form.js:144`, `views/profile.js:102`, `views/recipes.js:35`; `product-form.js:424` („N Lebensmittel ohne Strichcode“, the same in singular and plural) and `cookedText` in `views/collections.js:286` (days ≥ 2, weeks ≥ 2). Not a plural bug, but worth a look while there: `views/collections.js:95` says „Ein Rezept ist vielleicht doppelt“ for one pair of recipes, while more pairs read „n Rezeptpaare sind vielleicht doppelt“.

## Fix idea
- A small count helper (e.g. `count(n, 'Zutat', 'Zutaten')`) in the shared `js/format.js`, used in `recipeCard` and in the tracker's copy dialog; or inline `n === 1 ? '1 Zutat' : …` as elsewhere.
- Tests: `meal_planner/tests/test_ui.py`, a recipe with one ingredient shows „1 Zutat“ on its card; `nutrition_tracker/tests/test_ui.py`, copying from a day with one entry shows „1 Eintrag“. If a helper goes into `format.js`, a table test for it.
- Release: patch bump of the Essensplaner with a CHANGELOG entry; the Ernährungstagebuch too if its copy dialog is fixed with it (and both if `shared/js/format.js` changes, since it ships in both).
