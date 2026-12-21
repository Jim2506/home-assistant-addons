# 0034: Products from barcodes, nutrition calculated from ingredients

- **Status:** accepted; estimates are in the backup file since [0065](0065-complete-backups.md); the list's product and the day total since [0066](0066-day-kcal-and-list-products.md)
- **Date:** 2026-12-20

## Context

- The values from 0033 are per dish: taken from the source or guessed by the model for the standard variant. The household mostly buys light products ("Hackfleisch", "Frischkäse" in the recipe are 5 % beef and Frischkäse light at home), so the values come out too high.
- The household wants to replace FDDB with tracking in this add-on. The target picture is in [nutrition-tracking.md](../nutrition-tracking.md). Products come first (phase 1); the diary comes later, once the target picture is agreed.
- Both phones are Android with the Companion app; HA is reached through Nabu Casa (HTTPS, so the camera is allowed in the WebView).

## Decision

- **Tables** (new in `SCHEMA`, no migration needed):
  - `products`: EAN (unique, optional), name, brand, quantity, package and piece weight, picture, the eight values of the EU nutrition table per 100 g, portions, source.
  - `ingredient_products`: ingredient name (casefolded) → product. A link holds for that ingredient in every recipe.
  - `ingredient_estimates`: generic values per 100 g and weights per counted unit for ingredient names without a product.
- **Finding a product:**
  1. Scanning: live with the browser's `BarcodeDetector` on the camera picture where available (Chrome on Android). Otherwise a photo of the barcode: decoded by the browser, else the model reads the digits. The number can always be typed in. EAN check digits are validated on both sides.
  2. Lookup: own products first, then Open Food Facts (`products.lookup_off`, generic User-Agent, no personal data). The draft is shown for checking, never saved unasked.
  3. Unknown to Open Food Facts, or without barcode: photos of the front and the nutrition table; the model reads name, brand, quantity and values (`importer.read_product`). Typing in by hand is always possible.
  - The front photo (own) or the Open Food Facts picture (downloaded only from openfoodfacts.org) is stored as `thumbs/p<id>.jpg`.
- **Linking:** after saving a new product, "Für welche Zutaten?" lists ingredient names, the ones matching the product name first. In a recipe, tapping an ingredient offers scan, own products, or removing the link. The linked product shows under the ingredient. Merging ingredients carries a link over to the target name.
- **Calculation** (`products.recipe_nutrition`): grams per ingredient from g/kg/ml/l, EL/TL (the spoon table from `units.js`), Prise. Stk./Dose/Packung use the product's piece/package weight, else the estimated weight for that unit. Values come from the product, else the estimate. Ingredients without amount count as nothing; those without values or weight are listed as missing. A macro a counted product lacks is left out (shown as unknown), not counted as 0.
- **Which values a recipe shows** (`main.with_nutrition`, `recipe.nutrition` with `basis`):
  - calculated from the ingredients when a product of the household is involved, or when there are no other values, or when the other values are only the model's whole-dish guess and every ingredient could be counted;
  - otherwise the values of the source (or typed in) stay.
  - The recipe shows the basis: "Aus den Zutaten berechnet: 2 mit eigenem Produkt, 4 geschätzt, ohne Safran".
- **Estimates** (`importer.estimate_ingredients`, up to 40 names per request; standard variant, raw): asked for after an import (best effort), with "Zeiten und Nährwerte ermitteln", and by the bulk fill. The bulk fill's "missing" count now includes recipes whose ingredients lack values. A name or unit the model leaves open is stored as unknown, so it isn't asked for again.
- **Backup:** products (with picture and linked names) are in the backup file. On restore, the same EAN, or the same name and brand without EAN, is not duplicated. Estimates are not backed up; they can be asked for again.

## Consequences

- The recipe values follow what the household really buys, as far as products are linked. Generic estimates remain estimates and are marked as such.
- Existing installations see a hint to fill in the ingredient values: one model request per recipe (estimates are batched across a recipe's ingredients).
- Live scanning depends on `BarcodeDetector` and camera permission in the Companion app; still to be checked on both phones. Photo and typed number work everywhere.
- The shopping list does not show the linked product yet, and the planner has no day total yet; both are in the target picture.
