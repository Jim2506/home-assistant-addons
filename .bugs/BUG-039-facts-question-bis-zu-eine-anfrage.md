# BUG-039 — „Das sind bis zu eine Anfrage“ in the question of „Zeiten, Nährwerte und Saison ermitteln“ for one recipe

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-012, which fixed the same wording in the tidy question)
- **Test cases:** MP-ING-019 (in .tests/essensplaner/05-ingredients-and-cleanup.md) covers the dialog with 4 recipes only

## What happens
With exactly one recipe missing times, nutrition or season, „Hinweise“ → „Ermitteln“ asks: „Für 1 Rezept Zeiten, Nährwerte und Saison ermitteln? Das sind bis zu eine Anfrage an Claude mit dem API-Key des Add-ons; es läuft im Hintergrund.“ The verb („sind“) and „bis zu“ don't fit the singular.

## Steps to reproduce
1. Have all recipes complete except one (no times or nutrition).
2. Sammlungen → the hint „1 Rezept ohne vollständige Zeiten, Nährwerte oder Saison“ → **Ermitteln**.

## Expected
„… Das ist höchstens eine Anfrage an Claude …“ for one recipe; „Das sind bis zu n Anfragen an Claude …“ for more (as the tidy question in `views/ingredients.js:95` does since BUG-012).

## Cause
`meal_planner/app/static/js/views/collections.js:178` switches only the noun:
```js
`… Das sind bis zu ${n === 1 ? 'eine Anfrage' : `${n} Anfragen`} an Claude …`
```

## Fix idea
- `${n === 1 ? 'Das ist höchstens eine Anfrage' : `Das sind bis zu ${n} Anfragen`} an Claude …`.
- Tests: `meal_planner/tests/test_ui.py`, with one recipe missing facts, the question reads „Das ist höchstens eine Anfrage“; with two „Das sind bis zu 2 Anfragen“. Add the one-recipe case to MP-ING-019.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
