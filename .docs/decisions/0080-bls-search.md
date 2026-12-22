# 0080: The whole Bundeslebensmittelschlüssel as a search source in the tracker

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0079](0079-general-foods-merged-search-and-unlinked-ingredients.md) (general foods, one search with Open Food Facts), [0060](0060-outside-services-and-dependencies.md) (Open Food Facts' limits)

## Context

- **0079 ships 168 hand-picked foods from the BLS 4.0** as products: names you would type, other names, piece weights.
- **The whole table has 7,140 foods**, including:
  - 2,050 dishes (Gulasch, Erbsensuppe, Pizza Margherita);
  - 2,713 cooking variants of the same food ("Broccoli gekocht", "… gedünstet", "… tiefgefroren").
- **The problem left:** a dish or a food outside the 168 needed Open Food Facts, which finds branded products, or "allgemein schätzen", a paid Claude call that differs from one time to the next.
- **Loading all of it as products would hurt:**
  - search would drown in variants;
  - the phone's offline copy, the products page and the Essensplaner's product choice would carry 7,000 rows;
  - BLS names are technical ("Hühnerei roh") and have no portions.

## Decision

- **The table ships with the tracker as data, not as products.** `app/bls.json.gz` (about 150 KB, 7,120 foods with kcal, protein, carbohydrates, fat; 3 without them and 17 from the erratum are left out) is read once when first searched (`app/bls.py`).
  - `tools/bls.py` writes it and `foods.json` from the BLS Excel file, so a new BLS version is one run.
  - The values are as in 0079: available carbohydrates, salt as given, "<LOD", "<LOQ" and traces as 0.
  - **The BLS erratum (status August 2026) is applied where it touches these values.**
    - Section 3: the energy of 411 foods counts the available oligosaccharides twice. Their kcal are recomputed as ENERCC − 2 × OLSAC; the column is in the table. Six general foods change by 1 to 7 kcal (Honig 305 → 298, Kidneybohnen, weiße Bohnen, Vollkornbrötchen, Brezel, Croissant).
    - Section 6: the fat of raw anchovy is too high, and so is the energy of the 16 foods made with it. The erratum gives no corrected values, so these 17 are left out rather than shown wrong.
    - The other sections (vitamin A, iodide, calcium, zinc, phenylalanine) touch no value the tracker uses.
- **`GET api/products/bls?text=`** searches the names locally: no outside service, no limits, about 5 ms.
  - Every word must be in the name; a plural also finds the singular (as in 0079).
  - **Left out:** the 168 general foods (they are products already) and names that are products here already.
  - **Cooking variants only when the way of cooking is typed:** "broccoli" doesn't list "Broccoli gekocht", "broccoli gekocht" does.
  - **Ranking:** names with the first word as a word first ("Milch fettarm …" before "Milchschokolade"), then shorter, plainer names. At most 10.
- **In the add dialog the BLS comes after the own products and before Open Food Facts**, as a section "Bundeslebensmittelschlüssel", with "allgemein" in each row.
  - It shows only when fewer than 5 own products match. With more, the own products are enough, and more words narrow the search ("Brotsuppe" instead of "Brot").
  - It also shows in the recipe editor's ingredient search, which is the same dialog.
  - Not without connection: like Open Food Facts, it is searched in Home Assistant. The offline note already says that only what is on the phone is found.
- **Open Food Facts searches by itself only when own products and BLS foods together are fewer than 5.** A dish or a plain food rarely reaches Open Food Facts now; a brand ("Weihenstephan") still does. Its button stays for a tap.
- **A picked food becomes a product** (`POST api/products/bls {code}`, source "generic", the BLS name), like a pick from Open Food Facts.
  - A second pick of the same food finds that product.
  - From then on it is found among the own products, can get portions, and the Essensplaner can use it.
  - On the products page it is folded with the general foods.

## Consequences

- Dishes and less common foods have table values without Claude and without Open Food Facts.
- The add-on image grows by about 150 KB; the table is in memory (a few MB) only once someone has searched.
- BLS names stay as BLS writes them. A picked food can be renamed like any product.
- "allgemein schätzen" stays for what the table doesn't have.
