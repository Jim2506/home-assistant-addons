# BUG-211 — After an ingredient is removed, the next one can take over its product and marks

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-198)
- **Test cases:** none yet

## What happens
When an ingredient is removed and the recipe tidied before saving, the ingredient after it gets the removed one's product, and the recipe counts with the wrong nutrition. „Habe ich immer da“ moves the same way. By reading the code, ingredients left off the list and freezer marks also move without „Aufräumen“.

## Steps to reproduce
1. Save a recipe with Knoblauch, Basilikum and Käse, 2 Stk. each. Link Basilikum to a product.
2. In the editor remove Basilikum, tap „Aufräumen“, then „Speichern“.
3. Käse is now linked to that product.

## Expected
Käse has no product, and nothing of Basilikum goes to another ingredient.

## Cause
`renames()` in `meal_planner/app/tidy.py` pairs old and new ingredients by position. A removed (or inserted) row shifts the rest, and rows with the same amount and unit then look renamed. `carry_over()` moves the marks for every save, the products and pantry staples only with `tidied`. Since BUG-198 a row removed while „Aufräumen“ runs also stays removed, so it can lead here too.

## Fix idea
Let the editor send for each row the name it had in the stored recipe, so that a rename is known and not guessed. For requests without it, at least skip pairs whose old name is still in the new list or whose new name was in the old one.
