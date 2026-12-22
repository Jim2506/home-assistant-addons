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

- **168 foods ship with the tracker** in `app/foods.json`: fruit, vegetables, potatoes, bread, grains, meat, fish, dairy, nuts, and kitchen staples such as passierte Tomaten, Tomatenmark, Kokosmilch and water.
  - Values per 100 g come from the **Bundeslebensmittelschlüssel (BLS) 4.0** of the Max Rubner-Institut, the German national food composition table. Since December 2025 it is open data under CC BY 4.0. The BLS code is kept per food.
    - It is German: German foods and names, carbohydrates as "verfügbar" (without fibre, as on EU labels) and salt given directly, so nothing is converted.
    - Attribution, as CC BY asks: on the products page under "Allgemeine Lebensmittel", in `DOCS.md` and in the README.
    - A value BLS gives as below the limit of detection counts as 0; a value it doesn't give stays empty (only fibre of Ahornsirup).
  - **Sources considered:**
    - USDA FoodData Central was the first choice (public domain). Compared with a year of a real fddb diary, its values often differ from German food tables, by up to double for leek (61 kcal for the whole leek against about 30).
    - The Swiss food composition database is free to use with attribution and has German names too, but it describes Swiss foods; BLS is the German table.
    - Open Food Facts describes branded products, and its generic entries are user data of mixed quality.
  - Where BLS has no own entry, the nearest food gives the values: Cherrytomaten are Tomate, Rote Zwiebel is Speisezwiebel, Spitzpaprika is red Gemüsepaprika. Herbs BLS lacks (Dill, Koriander, Minze) are left out.
  - Each food has a German name, the weight of a piece where it has one (Banane 120 g, Lauch 200 g) and portions ("Scheibe", "Handvoll", "Dose").
- **Other names are part of the name**, after "/", as BLS and fddb write them: "Lauch/Porree", "Möhre/Karotte", "Körniger Frischkäse/Hüttenkäse". So every search finds them without a new column: the server, the offline copy on the phone, the recipe editor and the Essensplaner.
- **They are ordinary products with `source = "generic"`**, added by a migration (`catalog.seed_foods`). A product without EAN of the same name is left alone. They can be edited like every product; deleting one keeps the diary entries.
- **Search treats them like own products.**
  - What this person enters most comes first, as before.
  - Then the name that is the word ("Lauch/Porree"), then names starting with it, then other names starting with it ("Frühlingszwiebel/Lauchzwiebel"), then the rest ("Knoblauch"): `name_rank`.
  - A German plural finds the singular: a word is also tried without "en", "n", "e" or "s" when at least 4 letters stay ("Tomaten" finds "Tomate", "Möhren" finds "Möhre/Karotte"). The phone's offline search (`store.searchCopy`) does the same.
  - A general food with a piece weight starts in the amount form with "1 Stück". The search result notes "allgemein".
- **The products page folds them** under "Allgemeine Lebensmittel": a row "168 Lebensmittel ohne Strichcode" opens the list, with the source named. A filter searches them too.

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
  - **Allgemeines Lebensmittel**: with the tracker installed, the general foods whose name matches (`sameFood`). One of the food's names after "/" is the ingredient, its plural, or the ingredient with more after a comma, space or bracket ("Paprika" and "Paprika, rot"). Compound words don't count ("Tomaten" is not "Tomatenmark"). At least 4 letters;
  - **choosing a product**, with a filter beyond 6 products;
  - **Kein Produkt nötig.**
- **"Kein Produkt nötig"** (`PUT api/ingredients/loose`, table `loose_ingredients`) is for salt, water, spices: the ingredient keeps its general values and leaves the list. The marked ones are listed under it, and the dialog offers "Doch ein Produkt". Linking a product removes the mark. The marks are in the backup (`loose`).
- **Generic products without a link** are folded on the products page like in the tracker, so the page still shows the household's own products first. The backup leaves them out, since every tracker has them.

## Consequences

- Lauch, Banane or Vollkornbrot are found at once, with the same values every time, without Claude or Open Food Facts.
- Open Food Facts is asked less often than before: the app asks only when the own products have few matches and the typing has paused. Repeated searches come from the server's cache.
- The 168 foods are a fixed list. More can be added to `foods.json`; the migration has run once, so new foods need a new migration that calls `seed_foods` again (it skips the names that are there).
- Without the tracker, the Essensplaner has no general foods. "Zutaten ohne Produkt" and "Kein Produkt nötig" work alone.
