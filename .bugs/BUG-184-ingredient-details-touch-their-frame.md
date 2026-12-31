# BUG-184 — In the recipe editor, „Sorte, Zubereitung, Kategorie“ sticks to the edge of its frame

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (confirmed in code and seen in screenshots)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-165)
- **Test cases:** none yet

## What happens
The triangle and the second line of an ingredient's „Sorte, Zubereitung, Kategorie“ sit on the border, and the box is indented against the fields above it.

## Steps to reproduce
Edit a recipe and look at any ingredient.

## Expected
Some space between the text and the frame, and the box in line with the fields.

## Cause
`.list.ing-more { margin: 6px 16px 8px; }` in `meal_planner/app/static/css/app.css` has no padding at the sides.

## Fix idea
`margin: 6px 0 8px; padding: 0 12px`, checked in screenshots at 390 and 320 px. Release: Essensplaner patch.
