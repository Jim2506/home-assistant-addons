# BUG-089 — Decision 0078 links a file that doesn't exist

- **Add-on:** Essensplaner (docs)
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-30, during the analysis of feature 0009 at commit `4616df0` (read in the code, not reproduced in the app)
- **Test cases:** none yet

## What happens
The link to decision 0064 in decision 0078 leads nowhere.

## Steps to reproduce
1. Open `.docs/decisions/0078-recipe-servings-meal-prep-and-seasons.md` and follow „0064“.

## Expected
It opens `0064-planning-and-cooking.md`.

## Cause
`.docs/decisions/0078-recipe-servings-meal-prep-and-seasons.md:6` links `0064-what-to-cook.md`.

## Fix idea
- Correct the link target.
- Tests: none (docs only).
- Release: none.
