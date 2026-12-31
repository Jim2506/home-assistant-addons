# BUG-195 — Changing an entry of a recipe shared by someone else says „Eigenes Rezept“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-154)
- **Test cases:** none yet

## What happens
The line under the title of the entry's form calls the recipe an own one, although another person shared it.

## Steps to reproduce
1. Ben shares a recipe with Anna.
2. Anna enters it and taps the entry.

## Expected
„von Ben“, or a neutral text such as „Rezept“.

## Cause
`amountForm()` in `nutrition_tracker/app/static/js/views/entry-form.js` takes every entry with a `recipe_id` for an own recipe.

## Fix idea
Look the recipe up in the copy on the phone (`mine`, `owner`), else say „Rezept“. UI test. Release: Ernährungstagebuch patch.
