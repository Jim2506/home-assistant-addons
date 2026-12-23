# BUG-043 — Offline entry of an Essensplaner recipe is dropped when that recipe was deleted before the sync

- **Add-on:** Ernährungstagebuch (with the Essensplaner)
- **Severity:** high
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-017, which covers own recipes and products only)
- **Test cases:** none yet (closest: NT-OFF-020 in .tests/ernaehrungstagebuch/09-offline.md, the product case fixed by BUG-017; NT-OFF-028, an Essensplaner recipe entered offline while the Essensplaner is down)

## What happens
Since BUG-017 (0.15.5) an entry made offline carries the values the phone shows (`fallback`), and the server keeps them when the product or own recipe was deleted before the change arrived. A recipe from the Essensplaner („Aus dem Essensplaner“) gets no fallback: when it was deleted in the Essensplaner (or lost its kcal there) before the phone syncs, the Essensplaner answers 404, the tracker passes the 404 on, the app counts it as refused and drops the entry with „Nicht gespeichert: Rezept nicht gefunden“. The meal eaten offline is lost, although the phone had its values.

## Steps to reproduce
1. Both add-ons; the Essensplaner recipe „Linsencurry“ is on the phone (Rezepte → Aus dem Essensplaner).
2. Phone offline: enter 1 Portion Linsencurry.
3. In the Essensplaner (another device): delete Linsencurry.
4. Phone online: the entry disappears; toast „Nicht gespeichert: Rezept nicht gefunden“.

## Expected
As for products and own recipes: the entry is stored with the values the phone showed, without the recipe link (as entries keep their values when a recipe is deleted later).

## Cause
The app sends no fallback for an Essensplaner recipe: `nutrition_tracker/app/static/js/store.js:312-313` (`bodyOf`) only for a product or own recipe:
```js
const fallback = (req.body.product_id != null || req.body.recipe_id != null) && shown?.basis
  ? { name: shown.name, brand: shown.brand ?? null, basis: { ...shown.basis, per_portion: !!shown.basis.per_portion } } : null;
```
And the server only uses it on that path: `nutrition_tracker/app/diary.py:83-85` takes the Essensplaner recipe without any fallback, while `diary.py:94-101` catches the 404 only for `get_recipe`/`get_product`. The Essensplaner recipe is fetched before the transaction in `nutrition_tracker/app/routes/diary.py:30` (`planner = planner_recipe(b.planner_recipe_id) if needs_planner(b, before) else None`); `nutrition_tracker/app/planner.py:44-49` raises the Essensplaner's status as is, and `meal_planner/app/recipes.py:27-28` / `meal_planner/app/routes/link.py:50-51` answer 404 for a deleted recipe or one without kcal. 404 is in `REFUSED` (`api.js:18`), so `flush()` drops the change (`store.js:346`).

## Fix idea
- App: send the fallback also when `req.body.planner_recipe_id != null` (its basis is per portion, `per_portion: true`).
- Server: in `routes/diary.py`, catch a 404 from `planner_recipe` when the body has a fallback and pass no planner recipe on; in `entry_values`, use the fallback for the Essensplaner path too and store the entry with `planner_recipe_id = None` (and `plan_id` as it was). A 502 (Essensplaner down) must still fail, so the change waits (NT-OFF-028).
- Tests: `nutrition_tracker/tests/test_planner.py` (or `test_api.py`), `PUT api/entries/{id}` with `planner_recipe_id` of a recipe the stubbed Essensplaner answers 404 for, with a fallback: stored with the fallback values; without a fallback: 404 as now; with a 502: still 502. `nutrition_tracker/tests/test_ui.py`: an Essensplaner recipe entered offline and deleted before the sync stays in the diary.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
