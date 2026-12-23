# BUG-036 — Removing a product's kcal silently lowers the kcal of the own recipes that use it

- **Add-on:** Ernährungstagebuch
- **Severity:** high
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-020, which refuses entries without kcal)
- **Test cases:** none yet (closest: NT-REC-019 in .tests/ernaehrungstagebuch/06-recipes.md, recipe follows product changes; NT-REC-007, a product without kcal can't be added to a recipe)

## What happens
A product's kcal can be cleared and saved (Profil → Produkte und Nährwerte, or `PUT api/products/{pid}` with `kcal: null`; the Essensplaner edits the tracker's products through the same handler). Own recipes follow product changes, so every recipe item of that product gets the product's values with `kcal: null`; the item's previous kcal is overwritten and gone.

The recipe then counts that item as 0 kcal: its totals, its kcal per portion and its basis drop, without any notice. Since the recipe's basis still has a (too low) number, entering the recipe is accepted and stores too few kcal in the diary. The BUG-020 check („Für „…“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“) only catches it when the recipe is saved again in the editor: then saving is refused until the product has kcal again. The product creation form refuses nothing either: kcal is optional in `ProductIn`.

## Steps to reproduce
1. Own recipe „Müsli“ with 50 g Haferflocken (370 kcal/100 g) and 200 g Milch (64 kcal/100 g): 313 kcal.
2. Profil → Produkte und Nährwerte → Haferflocken → clear kcal → save.
3. Open the recipe: 128 kcal, the Haferflocken row without kcal. Enter a portion: 128 kcal in the diary.
4. Edit the recipe and save without changes: „Für „Haferflocken“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“
5. Set kcal back on the product: only then do the recipe and new entries of it show 313 kcal; entries made in between stay at 128.

## Expected
A recipe's kcal never drop silently because a product lost a value. What should happen instead is a product decision (see Fix idea).

## Cause
`nutrition_tracker/app/routes/products.py:167-175` `update_product` saves the product and calls `recipes_follow(c, pid)` with no check of kcal:
```python
write_product(c, b, data, pid)
recipes_follow(c, pid)
```
`nutrition_tracker/app/catalog.py:72-84` `recipes_follow` copies the product's basis, `kcal: None` included, into every item:
```python
basis = {k: p[k] for k in BASIS_KEYS}
...
run(c, "UPDATE recipe_items SET name=?, brand=?, image=?, basis=?, ...", ..., json.dumps(basis, ensure_ascii=False), ...)
```
`nutrition_tracker/app/nutrition.py:16-17` `recipe_out` counts an unknown value as 0 (`sum(v[k] or 0 for v in vals)`), so the recipe's basis has a number and `diary.py:102-103` (`if basis.get("kcal") is None`) lets the entry through. Only `recipes.py:65-66` (`item_rows`, on saving the recipe) refuses the item.

## Decision by the user (2026-12-23)
Refuse it: saving a product without kcal that own recipes use is refused with a message naming the recipes („„<Produkt>“ steckt in Rezepten (<Namen>). Ohne kcal lassen sie sich nicht mehr berechnen.“). Products used by no recipe may still lose their kcal. This is option 1 of "Fix idea".

## Fix idea
Options:
1. **Refuse** removing kcal from a product that own recipes use: `update_product` answers 400 „„<Produkt>“ steckt in Rezepten (<Namen>). Ohne kcal lassen sie sich nicht mehr berechnen.“ Simple, and keeps everything consistent; the user can still delete the product (recipes keep the items' last values, as after a delete).
2. **Allow with a warning**: the product form asks first („„Haferflocken“ steckt in 2 Rezepten. Ohne kcal fehlt es dort. Trotzdem speichern?“), and the recipe shows that an item has no kcal (as the editor's „ohne kcal“) and its kcal as incomplete. Needs UI work in both add-ons (shared `product-form.js`) and a flag on the recipe.
3. **Keep the items' old values**: `recipes_follow` takes the new values only for nutrients the product still has, and keeps an item's previous kcal (or all its previous values) when the product has none. Silent, but the recipe no longer matches the product.

Recommendation: option 1. It is the smallest change, it matches the rule since BUG-020 that nothing without kcal is entered, and it needs no new UI state; the message names the recipes so the user knows why. Products used by no recipe may still lose their kcal (BUG-020 refuses entering them, with a message).

- Tests: `nutrition_tracker/tests/test_recipes.py` — a product in a recipe, `PUT api/products/{pid}` with `kcal: null` answers 400 and the recipe's kcal are unchanged; a product in no recipe can still lose its kcal. A test through the Essensplaner's link route (`routes/link.py`, `PUT /products/{pid}`) answers the same.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry (and of the Essensplaner if its product form needs to show the refusal differently).
