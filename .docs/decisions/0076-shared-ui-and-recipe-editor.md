# 0076: Shared look and parts of both add-ons, one recipe editor, automatic categories

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0049](0049-module-split-and-shared-files.md) (shared files), [0019](0019-visual-system.md) (look), [0039](0039-tracker-overview-and-own-recipes.md) (own recipes), [0042](0042-tracker-essensplaner-link.md) (products shared through the link), [0068](0068-tidy-older-recipes-and-duplicates.md) (tidying)

## Context

The user cooked and shopped with the app for an evening and noted:

- The buttons at the bottom of sheets (cooking mode, the editor) did not sit on the lower edge on the phone.
- In cooking mode the screen went off.
- The two recipe editors looked and worked differently, although they do the same thing. Adding ingredients in the Essensplaner was awkward and error-prone: every row asked for a category, a recipe's collection was a dropdown with a second list of switches under it, tags were free text.
- The tracker's editor showed a letter tile as a stand-in photo.
- Ingredients could not be added by scanning a barcode.
- In the tracker, a recipe could only be entered whole. To have a shake with 400 ml milk instead of 300 ml, the user entered its ingredients one by one by hand.

## Decision

### Fixes

- **Sticky actions sit on the sheet's lower edge.** A sheet's end padding is one variable, `--pad-end` (on phones `--pad` plus `--safe-bottom`, HA's inset in the Companion app). `.actions.sticky` pulls itself down by it and puts it inside its own bar.
- **The screen stays on in cooking mode also over plain http.** `navigator.wakeLock` exists only in secure contexts, and HA is often opened as `http://…:8123`. Without it, or when it is refused, a muted looping one-pixel video (`media/awake.mp4`, 1.3 KB) plays while cooking mode is open, which keeps phones awake.

### Shared foundation (files both add-ons copy byte-identical, `tests/test_shared.py`)

- **`css/base.css`**: the theme variables and every rule both apps had the same, loaded before each app's own `app.css`, which keeps only what differs.
- **`js/format.js`, `js/icons.js`**: the union of both.
- **`js/product-form.js`**: scanning (camera, barcode photo, typed code), the unknown-product flow and the product form with portions. Each app plugs in what differs through `setProductHooks` (offline lookup, after saving, extra notes and buttons, the delete question).
- **`js/recipe-form.js`**: the parts of the recipe editors: the photo field (a preview only when there is a photo, no stand-in tile), one ingredient row (picture, name or product, the line under it, amount and unit, remove), the buttons under the rows. Each app keeps its own data and saving and reads the fields back by row and class.

### The Essensplaner's editor

- **Rows like the tracker's**: name, amount, unit; variant, preparation and category are folded into "Sorte, Zubereitung, Kategorie". The line under the name shows the category, the linked product and the variant.
- **The category is found, not chosen.** A row's category defaults to "automatisch" (`IngredientIn.category` `None`):
  - a name the recipes already have takes its category, shown at once;
  - new names get theirs when saving, from the model, in one call for all of them (`app/categories.py`, purpose `categories`, the cheaper model, counts against the person's daily limit);
  - without a key, at the limit or when the call fails, they stay "Sonstiges". A chosen category stays.
- **"Scannen"** adds the scanned product's name as an ingredient and links the product to that name (`PUT api/ingredients/product`), so its values count.
- **Collections as chips**: every collection to tick, and a field for a new one. The main collection stays the main one while it is ticked, else the first ticked becomes it; none: "Unsortiert".
- **Tags as chips**: the recipe's and all known tags to tick, a field to add one. "vegetarisch" (nothing from "Fleisch & Fisch") and "schnell" (30 minutes or less) are suggested, dashed, until ticked.
- The editor keeps a draft, so the scanner can open over it and come back with everything typed.

### The tracker's editor and "Zutaten einzeln eintragen"

- The editor is built from the same parts; "Zutat suchen", "Scannen" and "Ohne Produkt" sit under the rows.
- **"Zutaten einzeln eintragen"** on a recipe: its items for one portion, each amount and unit changeable, items can be left out, the total shown as they change. "Eintragen" makes one entry per item (a product entry, or a quick entry for an item without product); the recipe stays as it is. Undo removes them all.
- An entry does not follow later changes of its recipe; the user decided against a "Werte aus dem Rezept übernehmen".

## Consequences

- A change to the look or the shared parts happens once and is copied; `test_shared.py` fails until both copies match.
- Saving a recipe with new ingredient names can take a model call (a few seconds, a little cost); known names cost nothing.
- The video fallback uses a little battery while cooking mode is open.
