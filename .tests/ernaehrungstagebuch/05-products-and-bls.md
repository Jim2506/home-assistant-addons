# Ernährungstagebuch: Products, general foods and the BLS

**Scope:** **Profil** → **Produkte und Nährwerte** (`views/products.js`, shared `product-form.js`), the product API (`routes/products.py`, `catalog.py`, shared `product_data.py`): own products (create, edit, delete for everyone, portions, pictures, EAN uniqueness, limits), the 168 general foods from `foods.json` (BLS 4.0 values) and their sync at every start (`catalog.sync_foods`, decision 0081), and the full Bundeslebensmittelschlüssel search (`bls.py`, `bls.json.gz`) where a pick becomes a product (decision 0080).

**Preconditions / test data**
- Persons Anna and Ben; products page reachable from **Profil**.
- Own products: „Haferflocken“ (EAN A), „Skyr“ (EAN B), more than 6 products in total (the filter field appears only then).
- One diary entry and one recipe using „Skyr“.
- A JPEG photo < 5 MB, a PNG, and a JPEG > 5 MB for picture tests.
- Product limits (product_data.py): name 1–200 chars; kcal 0–1000 per 100 g; other nutrients 0–100 g per 100 g; package and piece weight > 0 and ≤ 100000 g; portion grams > 0 and ≤ 10000; at most 10 portions.

### NT-PROD-001 — Products page layout
**Priority:** P2   **Type:** Functional
**Preconditions:** Own products and the general foods present.
**Steps:**
1. **Profil** → **Produkte und Nährwerte**.
2. Tap the folded row under „Allgemeine Lebensmittel“; tap it again.
**Expected:**
- Intro „Produkte mit ihren Nährwerten, für alle in diesem Home Assistant. …“; buttons **Produkt scannen** and **Von Hand**.
- „Eigene Produkte“ sorted by name (German collation); each note „<kcal> kcal / 100 g · <Quelle>“ (e.g. „Open Food Facts“, „eigene Angaben“, „von Fotos“, „geschätzt“).
- Folded row „168 Lebensmittel ohne Strichcode“ with the BLS attribution „… Werte: Bundeslebensmittelschlüssel 4.0, Max Rubner-Institut (CC BY 4.0)“; expanding lists them, the row reads „Weniger anzeigen“.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_the_general_foods_are_folded_on_the_products_page`

### NT-PROD-002 — Filter the products page
**Priority:** P3   **Type:** Functional
**Preconditions:** > 6 products.
**Steps:**
1. Type „skyr“ in „Produkte filtern …“; then „Apfel“; then „xyz“.
**Expected:**
- Case-insensitive match on name and brand; general foods are included while filtering (unfolded).
- „xyz“: „Kein Produkt gefunden.“
- With ≤ 6 products the filter field is not shown.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_fresh_data_doesnt_take_the_filter_away_while_typing`

### NT-PROD-003 — Create a product by hand with portions
**Priority:** P1   **Type:** Functional
**Preconditions:** none
**Steps:**
1. **Von Hand**: Name „Vollkornbrot“, Marke „Bäcker X“, Füllmenge „500 g“, Packung (g) 500, kcal 220, Eiweiß 8, Kohlenhydrate 40, Fett 2.
2. **Portion** → „Scheibe“ 45; **Speichern**.
3. Enter it in the diary as 2 × „Scheibe (45 g)“.
**Expected:**
- Toast „Produkt gespeichert“; listed under „Eigene Produkte“ with „220 kcal / 100 g · eigene Angaben“.
- Amount form offers g, ml, „Scheibe (45 g)“, „Packung (500 g)“; 2 Scheiben = 90 g = 198 kcal.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_product_by_hand_with_a_portion`

### NT-PROD-004 — Product form validation (client)
**Priority:** P2   **Type:** Negative
**Preconditions:** Product form open.
**Steps:**
1. Empty name → **Speichern**.
2. EAN „1234“.
3. Portion with name but no grams; portion with grams 0.
4. kcal „zwölf“.
**Expected:**
- 1: „Bitte einen Namen angeben.“
- 2: „Die EAN-Nummer stimmt nicht.“
- 3: „Jede Portion braucht einen Namen und Gramm.“
- 4: „Gewichte und Nährwerte müssen Zahlen sein.“
- An empty portion row (no name, no grams) is ignored on saving.
**Automated:** none (manual only)

### NT-PROD-005 — Product value limits (server)
**Priority:** P2   **Type:** Negative
**Preconditions:** Product form open.
**Steps:**
1. kcal 1001; Fett 101; Salz -1; Packung (g) 0; portion grams 10001; a 201-character name via API.
2. kcal 1000, Fett 100 → **Speichern**.
**Expected:**
- 1: error under the form „Ungültige Eingabe: kcal“ / „… Fett“ / „… Salz“ / „… Packungsgewicht“ / „… Portionen 1. Gramm“ / „… Name“.
- 2: saved.
**Automated:** none (manual only)

### NT-PROD-006 — Duplicate EAN refused
**Priority:** P2   **Type:** Negative
**Preconditions:** Skyr has EAN B.
**Steps:**
1. **Von Hand** with EAN B → **Speichern**.
2. Edit Haferflocken and set its EAN to B.
**Expected:**
- Both: „Dieses Produkt ist schon gespeichert: „Skyr“.“ (HTTP 409); nothing changed.
**Automated:** `nutrition_tracker/tests/test_api.py::test_duplicate_ean_is_refused`

### NT-PROD-007 — Edit a product: diary keeps, recipes follow
**Priority:** P1   **Type:** Regression
**Preconditions:** Skyr 63 kcal; diary entry 200 g Skyr (126 kcal); recipe with 200 g Skyr.
**Steps:**
1. Edit Skyr: kcal 70, name „Skyr natur“; **Speichern**.
2. Check the diary entry and the recipe.
**Expected:**
- Diary entry unchanged: still „Skyr“, 126 kcal.
- Recipe item now „Skyr natur“ and 140 kcal; recipe totals recalculated.
**Automated:** `nutrition_tracker/tests/test_api.py::test_changing_the_product_does_not_rewrite_the_diary`, `nutrition_tracker/tests/test_recipes.py::test_recipe_follows_product_changes_and_keeps_deleted_products`

### NT-PROD-008 — Removing a portion used in a recipe
**Priority:** P2   **Type:** Edge case
**Preconditions:** Recipe uses 2 × „Scheibe (45 g)“ of Vollkornbrot.
**Steps:**
1. Edit Vollkornbrot: remove the „Scheibe“ portion; **Speichern**.
2. Open the recipe.
**Expected:**
- The item becomes „90 g“ (its grams kept, unit g); totals unchanged.
- Changing the portion to 50 g instead makes the item 100 g.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipe_items_follow_the_weight_of_a_portion`

### NT-PROD-009 — Delete a product for everyone
**Priority:** P1   **Type:** Functional
**Preconditions:** Skyr in Anna's favourites, Ben's „Zuletzt gesucht“, a diary entry and a recipe.
**Steps:**
1. Edit Skyr → **Löschen**; confirm the question „„Skyr“ für alle löschen? Bereits Eingetragenes bleibt im Tagebuch.“
**Expected:**
- Toast „Produkt gelöscht“; product gone for Anna and Ben, removed from favourites and „Zuletzt gesucht“.
- Diary entry keeps name and values but loses its picture; it can still be edited (amount scales from its copy).
- Recipe item shows „· Produkt gelöscht“ and keeps its values.
- No undo (question instead) — deletion is final.
**Automated:** `nutrition_tracker/tests/test_api.py::test_deleting_a_product_keeps_the_diary`, `nutrition_tracker/tests/test_recipes.py::test_entry_of_a_deleted_product_or_recipe_can_still_be_changed`

### NT-PROD-010 — Product picture
**Priority:** P2   **Type:** Functional
**Preconditions:** Product form of Haferflocken.
**Steps:**
1. Tap **Foto**, choose the JPEG < 5 MB; **Speichern**.
2. Repeat with the PNG and with the JPEG > 5 MB (via API with raw base64 if the phone shrinks it).
**Expected:**
- 1: picture shown in lists, search and new entries (scaled to max 1600 px on the phone).
- 2: „Das Foto muss ein JPEG-Bild sein.“ (415) / „Das Foto ist zu groß (höchstens 5 MB).“ (413); product unchanged.
**Automated:** `nutrition_tracker/tests/test_product_data.py::test_own_photo_must_be_a_small_jpeg`

### NT-PROD-011 — Products are shared; any person can edit
**Priority:** P2   **Type:** Functional
**Preconditions:** Anna created „Testquark“.
**Steps:**
1. As Ben edit „Testquark“ kcal; as Anna reopen it.
**Expected:**
- Anna sees Ben's change (one catalog for the installation); the delete question says „für alle“.
**Automated:** `nutrition_tracker/tests/test_api.py::test_products_are_shared_between_persons`

### NT-PROD-012 — General foods: findable by other names and plurals
**Priority:** P2   **Type:** Functional
**Preconditions:** Fresh install.
**Steps:**
1. In the add dialog search „Porree“, „Hüttenkäse“, „Tomaten“, „Karotte“.
**Expected:**
- Each finds the general food (names with alternatives after „/“, e.g. „Lauch/Porree“, „Möhre/Karotte“), marked „· allgemein“; exact/alternative name matches rank first.
**Automated:** `nutrition_tracker/tests/test_api.py::test_general_foods_are_products_that_start_with_the_word_first`, `nutrition_tracker/tests/test_ui.py::test_general_foods_are_found_and_entered_by_the_piece`

### NT-PROD-013 — General foods are added once and kept up to date at start
**Priority:** P1   **Type:** Regression
**Preconditions:** Installation with the general foods; restart possible.
**Steps:**
1. Restart the add-on twice.
2. Count products with source generic.
**Expected:**
- Still 168 general foods; no duplicates after restarts.
- A food added or corrected in a newer `foods.json` (add-on update) appears / gets the new values after the update's first start; recipes using it follow the new values, diary entries don't.
**Automated:** `nutrition_tracker/tests/test_migrations.py::test_the_general_foods_come_once_and_leave_own_products_alone`, `test_new_and_corrected_general_foods_reach_an_installation_but_not_what_it_changed`

### NT-PROD-014 — Household edits of a general food survive updates
**Priority:** P1   **Type:** Regression
**Preconditions:** General food „Apfel“.
**Steps:**
1. Edit „Apfel“ (e.g. piece weight 180 g); delete general food „Rosenkohl“.
2. Install an add-on version whose `foods.json` corrects „Apfel“ and „Rosenkohl“ (or simulate by editing `foods_shipped`), restart.
**Expected:**
- „Apfel“ keeps 180 g and the household's values; „Rosenkohl“ is not re-created.
**Automated:** `nutrition_tracker/tests/test_migrations.py::test_new_and_corrected_general_foods_reach_an_installation_but_not_what_it_changed`

### NT-PROD-015 — Own product with a general food's name blocks it
**Priority:** P3   **Type:** Edge case
**Preconditions:** Install where an own product without EAN named „Banane“ existed before general foods arrived.
**Steps:**
1. Start the version that ships general foods.
**Expected:**
- No second „Banane“ is added (name match is case-insensitive, only products without EAN count).
**Automated:** `nutrition_tracker/tests/test_migrations.py::test_the_general_foods_come_once_and_leave_own_products_alone`

### NT-PROD-016 — BLS search appears when few own products match
**Priority:** P2   **Type:** Functional
**Preconditions:** Online.
**Steps:**
1. In the add dialog search „Gulasch“, then „Erbsensuppe“.
2. Search „Brokkoli“ and then „Brokkoli gekocht“.
3. Search „Apfel“ (a general food).
**Expected:**
- Section „Bundeslebensmittelschlüssel“ with up to 10 foods („<kcal> kcal / 100 g · allgemein“), names starting with the word first, then shorter names.
- Cooked/frozen variants („gekocht“, „tiefgefroren“, …) only appear when that word is typed.
- General foods and foods already saved as products (by name) are not listed twice.
- Not shown when 5 or more own products match, for 1-character searches, or offline.
**Automated:** `nutrition_tracker/tests/test_api.py::test_the_bls_search_finds_foods_and_dishes_and_a_pick_becomes_a_product`

### NT-PROD-017 — Picking a BLS food makes it a product once
**Priority:** P1   **Type:** Functional
**Preconditions:** „Gulasch“ not yet a product.
**Steps:**
1. Tap a BLS result „Gulasch …“; enter 300 g.
2. Search „Gulasch“ again.
**Expected:**
- Product created with source „allgemein (Bundeslebensmittelschlüssel)“ and its BLS code; amount form opens; entry saved.
- Second search lists it among own products (and in „Zuletzt gesucht“), no longer in the BLS section; picking again never creates a duplicate.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_dish_from_the_bls_is_entered_and_then_one_of_the_products`

### NT-PROD-018 — BLS pick API validation
**Priority:** P3   **Type:** Negative
**Preconditions:** API client.
**Steps:**
1. `POST api/products/bls` with `{"code": "x1"}` and with a well-formed but unknown code `{"code": "Z999999"}`.
2. `GET api/products/bls?text=a`.
**Expected:**
- 1: 422 „Ungültige Eingabe: BLS-Code“; 404 „Lebensmittel nicht gefunden“.
- 2: 422 (min. 2 characters).
**Automated:** none (manual only)

### NT-PROD-019 — Scan a product from the products page
**Priority:** P2   **Type:** Functional
**Preconditions:** Online; known OFF EAN not saved.
**Steps:**
1. **Produkt scannen** → type the EAN → **Suchen**; check the form; **Speichern**.
2. **Produkt scannen** with an own product's EAN.
**Expected:**
- 1: form with OFF notice and picture; after saving: toast „Produkt gespeichert“, back on the products page with the new product.
- 2: the existing product's form „Produkt bearbeiten“ opens (no duplicate).
**Automated:** partial: `nutrition_tracker/tests/test_api.py::test_lookup_prefers_own_product_then_open_food_facts`

### NT-PROD-020 — Bad data from Open Food Facts
**Priority:** P3   **Type:** Negative
**Preconditions:** An OFF product with absurd values (e.g. kcal > 1000 or text in numbers) — use the stubbed test data or a known broken OFF entry.
**Steps:**
1. Look it up and pick it.
**Expected:**
- Values outside the limits are dropped (empty) in the draft rather than failing; a product that cannot be stored at all answers „Open Food Facts liefert für dieses Produkt unbrauchbare Daten.“; kJ-only products get kcal = kJ / 4,184.
**Automated:** `nutrition_tracker/tests/test_off.py::test_a_broken_product_becomes_a_usable_draft`, `nutrition_tracker/tests/test_products.py::test_off_draft_converts_kj_and_takes_the_serving`

### NT-PROD-021 — Product picture only from Open Food Facts hosts
**Priority:** P2   **Type:** Security
**Preconditions:** API client.
**Steps:**
1. `POST api/products` with `image_url: "https://evil.example/x.jpg"` and with `http://images.openfoodfacts.org/...`.
**Expected:**
- Product saved without picture; no request to the foreign host (only https on openfoodfacts.org/.net, no redirects, max 5 MB, JPEG only).
**Automated:** `nutrition_tracker/tests/test_product_data.py::test_product_pictures_only_from_open_food_facts`

### NT-PROD-022 — Back gesture and phone layout on the products page
**Priority:** P3   **Type:** UX
**Preconditions:** Phone, 390 px.
**Steps:**
1. Open the products page, open a product form, use back twice.
**Expected:**
- First back closes the form, second returns to **Profil**; nutrient fields in a two-column grid, sticky **Speichern**/**Löschen** visible.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_the_back_gesture_closes_the_add_dialog_and_subpages`
