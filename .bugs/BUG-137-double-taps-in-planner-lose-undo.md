# BUG-137 — A double tap on three more buttons of the Planer loses „Rückgängig“

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-097)
- **Test cases:** none yet

## What happens
The second tap sends a second request that finds nothing left to do, and its toast replaces the first one with its „Rückgängig“:

- „Füllen“ in „Woche füllen“: „Für die freien Tage passt gerade kein Vorschlag.“ replaces „… eingeplant · Rückgängig“, although the meals were planned.
- „Woche auf die Einkaufsliste“: „Alle Rezepte der Woche stehen schon auf der Liste.“ replaces „1 Rezept auf die Liste · Rückgängig“.
- The cart chip of a meal that is on the list: the second DELETE answers without a recipe, so „Rückgängig“ restores nothing and the list stays empty.

## Steps to reproduce
Double tap each of the three buttons; for the cart chip then tap „Rückgängig“.

## Expected
One request, and its toast and undo stay.

## Cause
`meal_planner/app/static/js/views/planner.js`: `on('runFillWeek')`, `on('weekToList')` and the removal in `on('toggleCart')` don't run through `once()`, as in [BUG-097](BUG-097-double-tap-remove-breaks-cook-day-undo.md).

## Fix idea
Wrap the three in `once(el, …)`. A UI test for each. Release: Essensplaner patch.
