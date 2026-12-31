# BUG-154 — Changing an entry of an own recipe without weight says „Aus dem Essensplaner“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-102)
- **Test cases:** none yet

## What happens
The line under the title of the entry's form names the Essensplaner although it is an own recipe.

## Steps to reproduce
1. Create an own recipe „Kakao“ with only an ingredient without product („Kakao fertig“, 300 kcal).
2. Enter 1 Portion.
3. Tap the entry in the Tagebuch.

## Expected
„Eigenes Rezept“.

## Cause
`amountForm` in `nutrition_tracker/app/static/js/views/entry-form.js` tests `form.plannerId != null || basis.per_portion` before `isRecipe`. Own recipes without weight have `per_portion` too.

## Fix idea
Test `isRecipe` before `basis.per_portion`, and keep `per_portion` for entries whose Essensplaner link is gone. Check what an entry of a deleted own recipe says. UI test. Release: Ernährungstagebuch patch.
