# 0079: General foods without barcode, one search with Open Food Facts, ingredients without product

- **Status:** accepted
- **Date:** 2026-12-22
- **Supersedes:** the button-only Open Food Facts search of [0038](0038-tracker-foundation-and-diary.md); the limit of 100 product reads a minute of [0060](0060-outside-services-and-dependencies.md)
- **Context of:** [0034](0034-products-and-ingredient-nutrition.md) (products and ingredient nutrition), [0042](0042-tracker-essensplaner-link.md) (products in the tracker), [0057](0057-data-at-the-boundaries.md)

## Context

- **Fruit, vegetables, bread or meat have no barcode.** In the tracker each of them was an Open Food Facts search, which finds branded products ("Lauch-Zwiebel-Suppe"), or an estimate by Claude, which costs money and differs from one time to the next. In the Essensplaner "Lauch" could only be linked to a scanned product, so it always stayed "geschätzt".
- **The tracker's search was two searches.** Typing searched the own products. Open Food Facts came only with a tap on "Bei Open Food Facts suchen", even when the own products had nothing.
- **Nothing showed which ingredients lacked a product.** Finding them meant opening recipe after recipe.

## Decision

### General foods (tracker)

- **About 150 foods ship with the tracker** in `app/foods.json`: fruit, vegetables, potatoes, bread, grains, meat, fish, dairy, nuts and more.
  - Values per 100 g come from USDA FoodData Central, SR Legacy (public domain), with the FDC id kept per food. Carbohydrates are given without fibre, as on EU labels; salt is sodium × 2.5.
  - Each food has a German name, the weight of a piece where it has one (Banane 120 g, Lauch 200 g) and portions ("Scheibe", "Handvoll").
  - Open Food Facts was considered as the source. It describes branded products, and its generic entries are user data of mixed quality, so USDA was chosen.
- **They are ordinary products with `source = "generic"`**, added by a migration (`catalog.seed_foods`). A product without EAN of the same name is left alone. They can be edited like every product; deleting one keeps the diary entries.
- **Search treats them like own products.** Words at the start of a name come first ("Lauch" before "Knoblauch"). A general food with a piece weight starts in the amount form with "1 Stück". The search result notes "allgemein".
- **The products page folds them** under "Allgemeine Lebensmittel": a row "149 Lebensmittel ohne Strichcode" opens the list. A filter searches them too.

### One search (tracker)

- **Open Food Facts follows on its own.** After a pause of 1.2 s in typing, the app searches Open Food Facts when all of these hold:
  - the device is online;
  - the own products and general foods have fewer than 5 matches;
  - the text has at least 3 characters.

  Its results come below the own ones ("Suche bei Open Food Facts …" while waiting), without products whose EAN is already among the own results. With 5 or more own matches, the chip "Bei Open Food Facts suchen" stays and searches on a tap. "„…“ allgemein schätzen" stays after it.
- **Open Food Facts' limits are kept.** Its API documentation allows 10 searches and 15 product reads a minute per client, and asks not to search while typing. Therefore:
  - The app waits for a pause, and the server keeps answers for 15 minutes (`off.cached`).
  - Searches the app starts itself (`GET api/products/off?auto=1`) stop at 6 a minute (`off.AUTO_SEARCHES`), so a tap still has searches left.
  - Product reads are now limited to 15 a minute (was 100).
  - Over the limit, the app says "Open Food Facts: gerade zu viele Suchen." instead of an error.
- **search-a-licious, the new Open Food Facts search, was not used.** It is not documented as stable for outside clients, so the classic `cgi/search.pl` stays.

### Ingredients without product (Essensplaner)

- **The products page starts with "Zutaten ohne Produkt"**: ingredient names of the recipes with neither a linked product nor the "Kein Produkt nötig" mark (`GET api/ingredients/unlinked`).
  - They are sorted by how many recipes use them, so one tap helps the most recipes.
  - Each row shows "in 3 Rezepten · category". The list shows 8, with "Alle N zeigen".
- **Tapping a row opens the ingredient dialog the recipe view already uses.** The dialog offers:
  - **Scannen**;
  - **Allgemeines Lebensmittel**: with the tracker installed, the general foods whose name matches (equal, or one starts with the other, at least 4 letters);
  - **choosing a product**, with a filter beyond 6 products;
  - **Kein Produkt nötig.**
- **"Kein Produkt nötig"** (`PUT api/ingredients/loose`, table `loose_ingredients`) is for salt, water, spices: the ingredient keeps its general values and leaves the list. The marked ones are listed under it, and the dialog offers "Doch ein Produkt". Linking a product removes the mark. The marks are in the backup (`loose`).
- **Generic products without a link** are folded on the products page like in the tracker, so the page still shows the household's own products first. The backup leaves them out, since every tracker has them.

## Consequences

- Lauch, Banane or Vollkornbrot are found at once, with the same values every time, without Claude or Open Food Facts.
- Open Food Facts is asked less often than before: the app asks only when the own products have few matches and the typing has paused. Repeated searches come from the server's cache.
- The 150 foods are a fixed list. More can be added to `foods.json`; the migration has run once, so new foods need a new migration that calls `seed_foods` again (it skips the names that are there).
- Without the tracker, the Essensplaner has no general foods. "Zutaten ohne Produkt" and "Kein Produkt nötig" work alone.
