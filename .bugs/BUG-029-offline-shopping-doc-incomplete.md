# BUG-029 — „Einkaufen ohne Empfang“ misses three actions that need the server

- **Add-on:** Essensplaner
- **Kind:** docs (the doc is wrong)
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-SHOP-024 (in .tests/essensplaner/07-shopping-list.md)

## The doc says
`meal_planner/DOCS.md`, section „Einkaufen ohne Empfang“:

> Ohne Verbindung nicht möglich: die App neu öffnen (sie läuft über Home Assistant), Rezepte von der Liste nehmen und die ganze Liste leeren.

## The code does
`meal_planner/app/static/js/views/shopping.js` — three more actions go through `needsServer()` (lines 254-268) or ask the server first, and answer „Dafür ist eine Verbindung zu Home Assistant nötig.“ offline:

- `:279-289` `listServings` (the servings stepper of a recipe on the list): `needsServer(() => api('shopping/recipes/' + el.dataset.id, 'PUT', { servings }))`.
- `:292-311` `editListRecipe` (button „Zutaten auswählen“ / „N Zutaten weggelassen“): `recipe = await api('recipes/' + entry.recipe_id)`, offline the toast; saving uses `needsServer`.
- `:212-221` `editItem` (quantity/category of an item): `meta ||= await api('meta')`, offline the toast; `saveItem` (`:251`) uses `needsServer`.

The code comment at `:209-210` says „Needs the server.“, so this is intended. (The stepper's number is changed on screen before the request; check during the fix that it shows the server's value again after the offline toast.)

## Fix idea
Change the doc. Proposed sentence:

> Ohne Verbindung nicht möglich: die App neu öffnen (sie läuft über Home Assistant), Rezepte von der Liste nehmen, ihre Portionen ändern oder ihre Zutaten auswählen, Menge oder Kategorie eines Artikels ändern und die ganze Liste leeren.

Release: bump the Essensplaner's patch version and add a `CHANGELOG.md` entry.
