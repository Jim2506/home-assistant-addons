# BUG-098 — Chips with a checkbox are stacked in sheets instead of on one line

- **Add-on:** both (shared CSS)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during the analysis of feature 0008 at commit `4616df0`; reproduced in Edge against the running app
- **Test cases:** none yet

## What happens
In a sheet or form page the check circle of a toggle chip sits above its text instead of beside it, so the chips are 48 px high and look broken. Seen in „Liegt im Tiefkühler“ (⋮ of a planned meal) and in „Woche füllen“ (also in `screenshots/fill-week.png`).

## Steps to reproduce
1. Planer → „Woche füllen“, or ⋮ of a planned recipe.
2. Look at the chips under „Aus den Sammlungen“ or „Liegt im Tiefkühler“.

## Expected
Circle and text on one line, as `align-items` and `gap` of `.chip` intend.

## Cause
`shared/app/static/css/base.css:259`, `:is(dialog, .form-page) label { display: block; … }`, is more specific than `.chip { display: inline-flex; … }` (`:204`), and `label.chip.toggle` (`:218`) sets no `display`.

## Fix idea
- Add `display: inline-flex` to `label.chip.toggle` with enough specificity to win over the label rule, in `shared/`, then sync. Retake the screenshots.
- Tests: `tests/test_ui.py`, the computed `display` of a toggle chip in a sheet.
- Release: both (shared file).
