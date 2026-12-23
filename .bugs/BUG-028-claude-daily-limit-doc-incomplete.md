# BUG-028 — `claude_daily_limit` doc doesn't list tidying and categories

- **Add-on:** Essensplaner
- **Kind:** docs (the doc is wrong)
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-ING-022 (in .tests/essensplaner/05-ingredients-and-cleanup.md)

## The doc says
`meal_planner/DOCS.md`, options table, row `claude_daily_limit`:

> Höchstens so viele Anfragen an Claude pro Person und Tag (Rezept importieren, Zeiten und Nährwerte ermitteln, Packung oder Strichcode lesen). Standard: 50, 0 = keine Grenze. Unabhängig davon sind es höchstens 10 pro Minute. Über das Handy geteilte Links zählen zusammen als eine Person.

## The code does
Besides import, facts and package/barcode reading (`routes/imports.py`, `routes/products.py`), three more things count against the limit:

- `meal_planner/app/routes/cleanup.py:12` — `POST api/recipes/tidy` (the tidy proposal in the editor) has `dependencies=[Depends(claude_action)]`, one action per proposal.
- `meal_planner/app/routes/cleanup.py:32` — the bulk tidy run („Aufräumen“ under „Ältere Rezepte aufräumen“): `claude.spend_or_429(person_of(request))  # one action for the whole run`.
- `meal_planner/app/routes/recipes.py:33,46` — saving a recipe in the editor calls `categories.fill(b.ingredients, person_of(request))`; `meal_planner/app/categories.py:65` `claude.spend(person)` counts one action when names without a known category go to the model (silently skipped, names stay „Sonstiges“, once the limit is reached).
- `meal_planner/app/categories.py:50,127` — items added to the shopping list by hand are sorted in with `LIST_PERSON = "list"`: they count together as one extra "person", like shared links.

## Fix idea
Change the doc (the code is intended, decisions 0050, 0068, 0076, 0077). Proposed row text:

> Höchstens so viele Anfragen an Claude pro Person und Tag (Rezept importieren, Zeiten und Nährwerte ermitteln, Zutaten aufräumen, Packung oder Strichcode lesen; dazu das Einsortieren neuer Zutaten beim Speichern eines Rezepts). Standard: 50, 0 = keine Grenze. Unabhängig davon sind es höchstens 10 pro Minute. Über das Handy geteilte Links zählen zusammen als eine Person, ebenso das Einsortieren von Hand hinzugefügter Artikel der Einkaufsliste. Ist die Grenze erreicht, landen neue Zutaten unter „Sonstiges“.

Release: DOCS.md ships with the add-on, so bump the Essensplaner's patch version in `meal_planner/config.yaml` and add a `CHANGELOG.md` entry.
