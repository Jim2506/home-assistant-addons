# Products and nutrition

**Scope:** The page **Produkte und Nährwerte** (Sammlungen → ⋮), scanning (live camera, barcode photo, typed EAN), Open Food Facts lookup, package photos read by Claude, the shared product form, linking products to ingredient names, „Zutaten ohne Produkt“ and „Kein Produkt nötig“, and how recipe nutrition is calculated from ingredients (own products, generic estimates, values of the source). Also the hand-over of products to the Ernährungstagebuch when both add-ons run. Sources: `meal_planner/app/routes/products.py`, `products.py`, `product_store.py`, `nutrition.py`, shared `off.py`, `product_data.py`, `static/js/views/products.js`, shared `js/product-form.js`, `views/recipe.js` (nutrition block), DOCS.md bullets „Produkte“ and „Aus den Zutaten berechnet“, decisions 0034, 0037, 0042, 0044, 0066, 0079.

**Preconditions / test data**
- Add-on running; phone with camera. Live scanning needs a browser with `BarcodeDetector` (Chrome on Android / Companion app on Android) **and** HA opened over **https**; iOS and http fall back to photo/typing.
- Internet access from the add-on (Open Food Facts). Valid `anthropic_api_key` for package/barcode photos.
- Known EANs: a product in Open Food Facts, e.g. `4000400130423` (verify beforehand), an EAN-13 with valid check digit unknown to OFF (generate one), an invalid one `4000400130424`.
- Recipes: „Pasta“ (2 servings) with 200 g Spaghetti, 1 Packung Frischkäse, 2 EL Olivenöl, 1 Prise Salz, Safran n.B.; a recipe whose source gave nutrition values; a recipe with estimated whole-dish values.
- **Ernährungstagebuch not installed** unless the case says otherwise (with it, products live in the tracker).

---

### MP-PROD-001 — Scan a known product (typed EAN) and save
**Priority:** P1   **Type:** Functional
**Preconditions:** No product with that EAN saved.
**Steps:**
1. Sammlungen → ⋮ → **Produkte und Nährwerte** → **Produkt scannen**.
2. Type the known EAN in „EAN-Nummer (unter dem Strichcode)“ → **Suchen**.
3. Check the form; tap **Speichern**.
**Expected:**
- Hint „<EAN> wird gesucht …“, then **Neues Produkt** with notice „Von Open Food Facts. Bitte prüfen und mit der Packung vergleichen.“, name (German name preferred), brand (first of OFF's brands), Füllmenge, Packung (g) from the product quantity, picture, values per 100 g (kcal from kJ ÷ 4,184 when only kJ is given).
- Save opens „Für welche Zutaten?“ (see MP-PROD-008). The picture is stored locally (`thumbs/p<id>.jpg`); one that takes longer than 1.5 s is added afterwards and shows the next time the page is loaded (feature 0007).
**Automated:** `meal_planner/tests/test_products.py::test_lookup_open_food_facts`, `meal_planner/tests/test_products.py::test_off_draft_maps_open_food_facts`, `meal_planner/tests/test_products.py::test_off_draft_converts_kilojoules`, `meal_planner/tests/test_ui.py::test_scan_a_product_and_link_it`

### MP-PROD-002 — Live camera scan
**Priority:** P2   **Type:** Functional
**Preconditions:** Android Companion app, HA over https, camera permission granted.
**Steps:**
1. **Produkt scannen**; hold an EAN-13 barcode in front of the camera.
2. Switch to another app while the scanner is open and come back.
3. Close the dialog.
**Expected:**
- Video with scan line and hint „Strichcode vor die Kamera halten.“; the code is read within seconds (EAN-13, EAN-8, UPC-A, UPC-E) and looked up automatically.
- The camera stops in the background and restarts on return; closing the dialog stops the camera (indicator off).
**Automated:** none (manual only)

### MP-PROD-003 — Scanner without live camera (http, iOS, denied permission)
**Priority:** P2   **Type:** Negative
**Preconditions:** a) HA opened over http at home; b) iPhone; c) camera permission denied; d) camera in use by another app.
**Steps:**
1. Open **Produkt scannen** in each situation.
**Expected:**
- a) „Live scannen geht nur, wenn Home Assistant über https geöffnet ist (z. B. über die Adresse von unterwegs). Foto vom Strichcode aufnehmen oder Nummer eintippen.“
- b) without BarcodeDetector over https: „Dieses Gerät kann Strichcodes nicht live lesen. Foto vom Strichcode aufnehmen oder Nummer eintippen.“
- c) „Die Kamera ist nicht freigegeben (Einstellungen der App bzw. des Browsers). …“; d) „Die Kamera wird gerade von einer anderen App benutzt. …“
- Button reads **Strichcode fotografieren** (no live) or **Foto vom Strichcode** (live).
**Automated:** none (manual only)

### MP-PROD-004 — Barcode from a photo
**Priority:** P2   **Type:** Functional
**Preconditions:** Device without BarcodeDetector (so Claude reads the photo); API key set.
**Steps:**
1. **Strichcode fotografieren** → take a sharp photo of a barcode.
2. Repeat with a photo without any barcode.
**Expected:**
- „Strichcode wird gelesen …“, then lookup as in MP-PROD-001 (one Claude request, listed under KI-Nutzung, counts toward `claude_daily_limit`).
- No barcode: „Kein Strichcode zu erkennen. Bitte die Nummer eintippen.“
- With BarcodeDetector the photo is decoded on the phone without a Claude call.
**Automated:** `meal_planner/tests/test_products.py::test_barcode_from_photo`, `meal_planner/tests/test_products.py::test_read_barcode_keeps_digits`

### MP-PROD-005 — EAN validation
**Priority:** P2   **Type:** Negative
**Preconditions:** Scanner open.
**Steps:**
1. Type the invalid-check-digit EAN → **Suchen**; type „123“; type a valid 12-digit UPC-A; type with spaces „4000 4001 30423“.
2. API: `GET api/products/lookup?ean=123`.
**Expected:**
- Wrong numbers: „Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (8, 12, 13 oder 14 Stellen).“
- Valid 12- and 14-digit codes are accepted too; spaces are removed.
- API: 400 „Ungültige EAN-Nummer. Bitte die Ziffern unter dem Strichcode prüfen.“
**Automated:** `meal_planner/tests/test_products.py::test_valid_ean`

### MP-PROD-006 — Unknown product: package photos or by hand
**Priority:** P1   **Type:** Functional
**Preconditions:** Valid EAN unknown to OFF; API key set.
**Steps:**
1. Type the unknown EAN → **Suchen**.
2. Tap **Fotos auslesen** without photos.
3. Take **Vorderseite** and **Nährwerttabelle** photos → **Fotos auslesen**.
4. Repeat, but take photos of something that is not a food package.
5. Repeat and choose **Von Hand eingeben**.
**Expected:**
- Dialog „Unbekanntes Produkt“: „Open Food Facts kennt <EAN> nicht. Fotografiere die Vorderseite und die Nährwerttabelle; Name und Werte werden dann ausgelesen.“
- 2: „Bitte zuerst mindestens ein Foto aufnehmen.“
- 3: buttons change to „Vorderseite aufgenommen“ / „Nährwerttabelle aufgenommen“; „Fotos werden gelesen …“; form with notice „Von den Fotos gelesen. Bitte prüfen und mit der Packung vergleichen.“, EAN prefilled, front photo as picture.
- 4: „Auf den Fotos ist kein Produkt zu erkennen.“
- 5: empty form with EAN and front photo (if taken).
- „Kein Strichcode? Packung fotografieren“ in the scanner opens „Packung fotografieren“ without EAN.
**Automated:** `meal_planner/tests/test_products.py::test_read_product_photos`, `meal_planner/tests/test_off.py::test_a_reading_without_a_product_gives_no_draft`, `meal_planner/tests/test_ui.py::test_unknown_product_typed_in_for_an_ingredient`

### MP-PROD-007 — Product form validation and limits
**Priority:** P2   **Type:** Negative
**Preconditions:** **Von Hand** on the products page.
**Steps:**
1. Save with empty name.
2. EAN „1234“.
3. Add a **Portion** with name but no grams; then grams „abc“.
4. kcal „1001“, Eiweiß „101“, Packung (g) „0“.
5. Decimal inputs „1,5“, „0,25“, „1.500“.
**Expected:**
- 1: „Bitte einen Namen angeben.“ 2: „Die EAN-Nummer stimmt nicht.“ 3: „Jede Portion braucht einen Namen und Gramm.“ / „Gewichte und Nährwerte müssen Zahlen sein.“
- 4: server rejects with German validation messages naming the fields (kcal ≤ 1000 per 100 g, nutrients ≤ 100 g, package/piece > 0 and ≤ 100000); the form stays open with the message under it.
- 5: parsed as 1.5, 0.25 and 1500.
- At most 10 portions; values stored rounded to 0,1.
**Automated:** `meal_planner/tests/test_products.py::test_product_validation_is_german`, `meal_planner/tests/test_product_data.py::test_product_model_checks_the_ean_and_empties`, `meal_planner/tests/test_product_data.py::test_validation_errors_name_the_fields_in_german`, `meal_planner/tests/test_ui.py::test_product_by_hand_with_portions`

### MP-PROD-008 — Link a new product to ingredients („Für welche Zutaten?“)
**Priority:** P1   **Type:** Functional
**Preconditions:** New product „Frischkäse light“ saved from the products page.
**Steps:**
1. In „Für welche Zutaten?“ type „frisch“ in „Zutaten filtern …“, tick „Frischkäse“ → **Fertig**.
2. Open recipe „Pasta“.
**Expected:**
- Ingredient names whose words match the product name are listed first; up to 30 shown; „Keine Zutat gefunden.“ when the filter matches none.
- Each tick saves at once; **Fertig** closes and the products page shows „… kcal / 100 g · für Frischkäse“.
- In the recipe the product appears under „Frischkäse“; nutrition per portion changes accordingly and the basis line counts it as „1 mit eigenem Produkt“. The link applies to every recipe with that ingredient name (case-insensitive).
**Automated:** `meal_planner/tests/test_products.py::test_linked_product_changes_the_recipe_nutrition`, `meal_planner/tests/test_ui.py::test_scan_a_product_and_link_it`

### MP-PROD-009 — Link from a recipe ingredient; choose, unlink
**Priority:** P1   **Type:** Functional
**Preconditions:** Two own products; recipe „Pasta“ open.
**Steps:**
1. Tap ingredient „Frischkäse“ → pick an own product under **Eigene Produkte**.
2. Tap it again → **Lösen**.
3. Tap it → **Produkt scannen** → scan a known product → **Speichern und weiter**.
4. Tap → **Zurück**.
**Expected:**
- 1: toast „„Frischkäse“ rechnet jetzt mit <Marke> <Name>.“; the recipe shows the product.
- 2: link removed; the recipe counts with general values again.
- 3: scanner titled „Produkt für „Frischkäse““; an already saved product links directly; a new one is saved and linked.
- 4: back to the recipe, nothing changed.
- With more than 6 products a filter „Produkte filtern …“ is shown; typing also finds general foods.
**Automated:** `meal_planner/tests/test_ui.py::test_recipe_ingredient_uses_an_own_product`, `meal_planner/tests/test_products.py::test_link_unknown_product_and_unlink`

### MP-PROD-010 — „Zutaten ohne Produkt“ and „Kein Produkt nötig“
**Priority:** P2   **Type:** Functional
**Preconditions:** 12 ingredient names without product.
**Steps:**
1. Open the products page.
2. Tap **Alle 12 zeigen**.
3. Tap „Salz“ → **Kein Produkt nötig**.
4. Open „Salz“ from a recipe ingredient (the „Kein Produkt nötig: …“ line is plain text) → **Doch ein Produkt**.
**Expected:**
- Heading „Zutaten ohne Produkt“, rows „<Name> · in N Rezepten · <Kategorie>“, most used first (ties alphabetical), 8 shown first.
- 3: toast „„Salz“ rechnet mit allgemeinen Werten.“; it leaves the list and appears in „Kein Produkt nötig: Salz“.
- 4: dialog says „Kein Produkt nötig: die Rezepte rechnen mit allgemeinen Werten.“; **Doch ein Produkt** puts it back into the list.
- Linking a product to a loose ingredient also removes the loose mark.
**Automated:** `meal_planner/tests/test_products.py::test_ingredients_without_product_and_those_that_need_none`, `meal_planner/tests/test_ui.py::test_ingredients_without_product_on_the_products_page`

### MP-PROD-011 — Edit and delete a product
**Priority:** P2   **Type:** Functional
**Preconditions:** Product linked to „Frischkäse“.
**Steps:**
1. Tap the product → change kcal → **Speichern**.
2. Tap it → **Löschen** → confirm.
**Expected:**
- Form shows „Verknüpft mit: Frischkäse“ and **Zutaten verknüpfen**; save toast „Produkt gespeichert“; recipe values update.
- Delete asks „„<Name>“ löschen? Verknüpfte Zutaten rechnen dann wieder mit allgemeinen Werten.“ (no `confirm()`); toast „Produkt gelöscht“; link removed, picture file removed; recipes fall back to estimates.
**Automated:** `meal_planner/tests/test_products.py::test_create_list_update_delete_product`

### MP-PROD-012 — Duplicate EAN and own product found first
**Priority:** P2   **Type:** Negative
**Preconditions:** Product with EAN X saved.
**Steps:**
1. Scan X again.
2. Create another product by hand with EAN X.
3. Edit a second product and set its EAN to X.
**Expected:**
- 1: the saved product opens (no OFF request); from an ingredient it links directly.
- 2/3: 409 „Dieses Produkt ist schon gespeichert: „<Name>“.“
**Automated:** `meal_planner/tests/test_products.py::test_duplicate_ean`, `meal_planner/tests/test_products.py::test_lookup_own_product_first`

### MP-PROD-013 — Open Food Facts unreachable or rate-limited
**Priority:** P2   **Type:** Negative
**Preconditions:** Block the add-on's internet (or OFF host); separately scan 16 different unknown EANs within a minute.
**Steps:**
1. Look up a new EAN while OFF is unreachable.
2. Do the 16 lookups.
3. Look up the same EAN twice within 15 minutes.
**Expected:**
- 1: „Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen.“ (details only in the log); the scanner stays open.
- 2: the 16th: „Open Food Facts erlaubt nur 15 Abfragen pro Minute. Bitte in N s noch einmal versuchen.“ (429).
- 3: second lookup answered from cache (no OFF request); an unknown answer is cached too, errors are not.
- The request's User-Agent is the generic add-on name, no personal data.
**Automated:** `meal_planner/tests/test_products.py::test_lookup_off_found_missing_and_unreachable`, `meal_planner/tests/test_off.py::test_a_product_asked_twice_is_fetched_once`, `meal_planner/tests/test_off.py::test_an_unknown_product_is_kept_too_but_not_an_error`, `meal_planner/tests/test_products.py::test_lookup_off_sends_no_personal_user_agent`

### MP-PROD-014 — Broken or odd Open Food Facts data
**Priority:** P3   **Type:** Edge case
**Preconditions:** A product in OFF with missing name, absurd values (kcal 5000/100 g) or brand list „A, B, C“.
**Steps:**
1. Look it up.
**Expected:**
- Form opens; implausible values are empty (kcal > 1000, others > 100 g dropped); brand „A“; texts cut to 200 characters; picture only if an http(s) URL.
- Saving requires a name.
**Automated:** `meal_planner/tests/test_off.py::test_a_broken_product_becomes_a_usable_draft`, `meal_planner/tests/test_off.py::test_the_repairs`

### MP-PROD-015 — Product pictures: only Open Food Facts, own photos JPEG ≤ 5 MB
**Priority:** P1   **Type:** Security
**Preconditions:** API access.
**Steps:**
1. `POST api/products` with `image_url: "https://evil.example/x.jpg"`, with `http://images.openfoodfacts.org/...`, with an `https://images.openfoodfacts.org/...` URL that redirects.
2. `POST api/products` with `photo` = base64 PNG; with a base64 JPEG > 5 MB.
3. In the form take a photo with **Foto**.
**Expected:**
- 1: product saved without picture (no request to foreign hosts, http refused, redirects not followed).
- 2: 415 „Das Foto muss ein JPEG-Bild sein.“; 413 „Das Foto ist zu groß (höchstens 5 MB).“
- 3: the phone shrinks the photo (≤ 1600 px) and it becomes the picture; no partial file remains when saving fails.
**Automated:** `meal_planner/tests/test_products.py::test_product_picture_from_open_food_facts_only`, `meal_planner/tests/test_product_data.py::test_product_pictures_only_from_open_food_facts`, `meal_planner/tests/test_product_data.py::test_own_photo_must_be_a_small_jpeg`, `meal_planner/tests/test_product_data.py::test_a_picture_is_written_whole_and_removed_with_its_transaction`

### MP-PROD-016 — Nutrition calculated from ingredients
**Priority:** P1   **Type:** Functional
**Preconditions:** „Pasta“ (2 servings): 200 g Spaghetti (estimate), 1 Packung Frischkäse linked to a product with Packung 200 g and 100 kcal/100 g, 2 EL Olivenöl (estimate), 1 Prise Salz, Safran n.B.; no source values.
**Steps:**
1. Open the recipe and read the nutrition line and the basis line.
2. Remove the package weight from the product; reopen.
**Expected:**
- kcal etc. per portion = sum(grams × value/100) ÷ servings, rounded to whole numbers; Frischkäse counts 200 g; Olivenöl 2 × 15 g = 30 g (EL default 15 g unless in the spoon table); Prise = 0,5 g; amount-free Safran counts as nothing.
- Basis line: „Aus den Zutaten berechnet: 1 mit eigenem Produkt, 3 geschätzt, ohne <Namen ohne Werte>“ (only ingredients that could not be counted are named).
- Step 2: „1 Packung“ cannot be weighed via the product; it uses the estimate's weight for „Packung“ if known, else Frischkäse is listed under „ohne …“.
- A macro missing in a counted product shows no value for that macro (not a too-low sum).
**Automated:** `meal_planner/tests/test_products.py::test_recipe_nutrition_prefers_the_product`, `meal_planner/tests/test_products.py::test_ingredient_grams`, `meal_planner/tests/test_products.py::test_recipe_nutrition_leaves_out_values_a_product_lacks`, `meal_planner/tests/test_products.py::test_recipe_nutrition_none_when_nothing_counts`

### MP-PROD-017 — Source values vs. calculated values
**Priority:** P2   **Type:** Functional
**Preconditions:** Recipe S with values from the source page; recipe E with model-estimated whole-dish values and one ingredient without estimate.
**Steps:**
1. Open S; link a product to one of its ingredients; reopen.
2. Open E; then give the missing ingredient values (e.g. „Zeiten und Nährwerte ermitteln“ or link a product).
**Expected:**
- S shows the source values (no „geschätzt“, no basis line) until a product is linked; then values are calculated „Aus den Zutaten berechnet …“.
- E shows the estimate with „geschätzt“ while an ingredient is missing; once every ingredient can be counted the calculated values replace it.
**Automated:** `meal_planner/tests/test_products.py::test_values_of_the_source_stay_until_a_product_is_linked`, `meal_planner/tests/test_products.py::test_whole_dish_guess_stays_while_ingredients_are_missing`

### MP-PROD-018 — Generic ingredient values are estimated once
**Priority:** P3   **Type:** Functional
**Preconditions:** API key; recipe import or „Zeiten und Nährwerte ermitteln“ for recipes with new ingredient names.
**Steps:**
1. Import a recipe with new ingredients; then import another sharing some names.
2. Let the value call fail (block network to Anthropic) during an import.
**Expected:**
- Each name/unit is asked once (batches of up to 40 names per call); names the model leaves open are stored as unknown and not asked again.
- Import still succeeds when the value call fails.
**Automated:** `meal_planner/tests/test_products.py::test_fill_estimates_asks_once_per_name_and_unit`, `meal_planner/tests/test_products.py::test_import_fills_ingredient_values`, `meal_planner/tests/test_products.py::test_import_succeeds_when_values_fail`

### MP-PROD-019 — Product link follows an ingredient merge
**Priority:** P3   **Type:** Integration
**Preconditions:** „Frischkäse“ linked; „Frischkäse light“ unlinked in another recipe.
**Steps:**
1. **Zutaten und Vorrat** → merge „Frischkäse light“ into „Frischkäse“.
**Expected:**
- Both recipes now count with the linked product; the shopping list shows the product under the merged item.
**Automated:** `meal_planner/tests/test_products.py::test_merge_moves_the_product_link`

### MP-PROD-020 — Products with the Ernährungstagebuch installed
**Priority:** P2   **Type:** Integration
**Preconditions:** Real HA with both add-ons running; the Essensplaner had 3 own products with links before the tracker was installed.
**Steps:**
1. Restart the Essensplaner; open **Produkte und Nährwerte**.
2. Scan a product in the Ernährungstagebuch; reopen the Essensplaner page.
3. Delete a product in the Essensplaner.
4. Stop the Ernährungstagebuch; reopen the page.
**Expected:**
- Notice „Die Produkte liegen im Ernährungstagebuch: Änderungen hier gelten auch dort, und dort gescannte Produkte stehen hier zur Auswahl.“; the 3 products moved once with their links.
- Tracker-scanned products are listed; general foods are folded under „Allgemeine Lebensmittel“ („N Lebensmittel ohne Strichcode“) unless linked to an ingredient; a general food matching an ingredient name is offered under „Allgemeines Lebensmittel“ in the link dialog.
- Deleting removes it in the tracker too (diary entries keep their values).
- With the tracker stopped the page shows the own products as of the move and a notice to start the tracker; changes are refused (X-LINK-013).
**Automated:** partial: `meal_planner/tests/test_tracker.py::test_own_products_move_once_with_their_links`, `meal_planner/tests/test_tracker.py::test_products_are_kept_in_the_ernaehrungstagebuch`, `meal_planner/tests/test_tracker.py::test_recipe_nutrition_uses_the_products_there` (the real two-add-on setup: manual)

### MP-PROD-021 — Claude limits for photo reading
**Priority:** P3   **Type:** Negative
**Preconditions:** `claude_daily_limit: 1`; API key set.
**Steps:**
1. Read package photos once; then try again; also try 11 barcode photos within a minute with a higher limit.
**Expected:**
- The second attempt is refused with the German daily-limit message; > 10 calls per minute are refused too; nothing is saved.
- Without API key photo reading reports a German error; typing the EAN and **Von Hand** still work.
**Automated:** none (manual only)

### MP-PROD-022 — Products page layout, filter and back
**Priority:** P3   **Type:** UX
**Preconditions:** > 6 own products, 390 px.
**Steps:**
1. Type in „Produkte filtern …“; clear it.
2. Use the back button in the header and the back gesture from an open product form.
**Expected:**
- Filter matches name and brand; „Kein Produkt gefunden.“ if none; the input keeps focus while typing.
- With no own products: „Noch keine eigenen Produkte. Scanne den Strichcode eines Produkts, das du oft kaufst, z. B. Frischkäse oder Hackfleisch.“
- Back gesture closes the form first, then leaves the page to Sammlungen; the header back button does the same.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`
