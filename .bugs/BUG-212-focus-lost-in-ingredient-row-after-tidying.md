# BUG-212 — Typing in an ingredient row stops when the answer of „Aufräumen“ arrives

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-124 and the verifier of BUG-198)
- **Test cases:** none yet

## What happens
What was typed before the answer stays, but the editor is drawn again and the field loses the focus: further letters go nowhere. For the title and the other fields with an `id`, BUG-124 gives the focus and the cursor back; the fields of an ingredient row aren't covered.

## Steps to reproduce
1. Tap „Aufräumen“ in the recipe editor.
2. Type in the name of an ingredient until after the answer has arrived.

## Expected
Focus and cursor stay in the field.

## Cause
The name, amount and unit fields of a row (`shared/app/static/js/recipe-form.js`) have neither an `id` nor a `data-act`, so `refocus()` in `shared/app/static/js/ui.js` can't tell which one had the focus and takes the heading.

## Fix idea
Redraw only the rows nobody touched and the line under them; or give the row fields a stable `id`. After a row was removed meanwhile, the focus must not go to another row (BUG-124).
