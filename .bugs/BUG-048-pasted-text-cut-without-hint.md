# BUG-048 — Pasted recipe text over 50 000 characters is cut without a hint

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-007)
- **Test cases:** none yet (closest: MP-IMP-006 in .tests/essensplaner/01-import.md, pasted text only)

## What happens
Since the fix of BUG-007 (0.42.5) the field „Optional: Beschreibungstext einfügen, falls der Link nicht klappt“ in „Rezept hinzufügen“ has `maxlength="50000"`. A longer paste (a whole web page or an e-book chapter) is cut by the browser to its first 50 000 characters, silently: the dialog shows no message, and „Importieren“ sends the cut text. If the recipe sits after the cut, Claude answers „kein Rezept im Text“ or extracts something else, and the user doesn't know why. The server's own limit (422 „Ungültige Eingabe: Text“) is never reached from the app.

Rare: a real recipe is far below 50 000 characters; it needs a paste of a whole page.

## Steps to reproduce
1. „Rezept hinzufügen“ → paste a text of more than 50 000 characters whose recipe is at the end (no link).
2. Look at the text field (cut, no message) → „Importieren“.

## Expected
When a paste is longer than the limit, a short German note in the dialog, e.g. „Der Text ist zu lang und wurde nach 50.000 Zeichen abgeschnitten.“ (or the paste is refused with that note), so the user can paste only the recipe part.

## Cause
`meal_planner/app/static/js/views/import.js:30` limits the field without any feedback:
```html
<textarea id="c" rows="4" maxlength="50000" aria-label="Beschreibungstext" ...></textarea>
```
The limit is `CAPTION_LIMIT = 50000` (`meal_planner/app/importer.py:144`, enforced by `models.py:50`); `tests/test_frontend.py:81` only checks that the two numbers match. `import.js:66` reads `$('#c').value` as it is; nothing compares it to the limit or listens to the paste.

## Fix idea
- On `paste` (or `input`) into `#c`, show the note in `#m` when the field's length reached `maxlength` (the browser already cut it); keep `maxlength`. Alternatively drop `maxlength` and check the length in `importRecipe` before sending, with the same note.
- Tests: `meal_planner/tests/test_ui.py`, paste (fill) 50 001 characters into `#c` → the note shows; a short text shows none.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
