# BUG-013 — „Was brauchst du?“ shows „1 Portionen“

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-SHOP-001 (in .tests/essensplaner/07-shopping-list.md)

## What happens
The dialog „Was brauchst du?“ always writes „Portionen“: for one serving it reads „<Titel> · 1 Portionen. Was du noch da hast, abwählen …“.

## Steps to reproduce
1. Plan a recipe for 1 serving.
2. Tap its cart chip **Einkaufsliste**.

## Expected
„<Titel> · 1 Portion. Was du noch da hast, abwählen: das wird nicht eingekauft.“

## Cause
`meal_planner/app/static/js/views/check.js:24`:
```js
<p class="mut">${recipe.title} · ${servings} Portionen. Was du noch da hast, abwählen: das wird nicht eingekauft.</p>
```
The planner has the right helper twice: `static/js/views/planner.js:77` and `static/js/plan-form.js:63` (`const portions = (n) => `${n} ${n === 1 ? 'Portion' : 'Portionen'}``).

## Fix idea
Move `portions()` into `static/js/format.js` (next to `recipeCount`), import it in `check.js`, `planner.js` and `plan-form.js`, and use `${portions(servings)}` at `check.js:24`.
- Test: a table-driven case for `portions` in `meal_planner/tests/test_ui.py` (`js` fixture: 1 → „1 Portion“, 2 → „2 Portionen“).
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
