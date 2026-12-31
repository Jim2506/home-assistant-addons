# Ernährungstagebuch: Adding food

**Scope:** The add dialog („<Mahlzeit> eintragen“, `views/add.js`): tabs **Suche** / **Favoriten** / **Rezepte**, search over own products, the Bundeslebensmittelschlüssel and Open Food Facts, „Kürzlich eingetragen“ with **+**, „Zuletzt gesucht“; the amount form and the quick entry (`views/entry-form.js`); favourites (`routes/favorites.py`); barcode scan (live, photo, typed EAN), unknown products by package photos, generic food estimates (`llm.py`, `routes/products.py`); Claude limits. Products page, BLS details and product form validation are in 05; recipes in 06.

**Preconditions / test data**
- Person Anna, today, slot times 11:00 / 15:00.
- Own products: „Haferflocken“ (370 kcal, portion „Esslöffel“ 10 g, EAN 4000000000006 is not needed), „Skyr“ (63 kcal/100 g, package 450 g), „Brot“ without kcal (to test missing values).
- General foods from foods.json present (168, e.g. „Apfel“ with piece weight, „Tomate“, „Möhre/Karotte“).
- Real EANs for Open Food Facts: one known (e.g. a common German yoghurt) and one unknown but valid checksum.
- For Claude cases: `anthropic_api_key` set (**real Anthropic key, costs money**); `claude_daily_limit` default 50.
- Camera cases: Android phone with Chrome, HA opened over **https**; iPhone/Safari for the no-live-scan path.

### NT-ADD-001 — Open the add dialog for a meal or by time
**Priority:** P1   **Type:** Functional
**Preconditions:** Tagebuch today, time 12:30.
**Steps:**
1. Tap **+** next to „Abend“.
2. Close; tap the floating **+** (Mahlzeit eintragen).
3. Go to yesterday and tap the floating **+**.
**Expected:**
- Step 1: title „Abend eintragen“.
- Step 2: title „Mittag eintragen“ (by the current time).
- Step 3: title „Mittag eintragen“ (other days use 12:00 for the choice); the amount form later shows „Für <Tag>“ and default time 12:30 (Frühstück 08:00, Mittag 12:30, Abend 19:00 on other days; if that time isn't in the meal by the person's slot times, half an hour after the meal's start (the start itself if the meal is shorter), e.g. Mittag 13:30 with „Mittag ab“ 13:00).
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_enter_a_product_from_the_search`

### NT-ADD-002 — Search and enter an own product in grams
**Priority:** P1   **Type:** Functional
**Preconditions:** Haferflocken exists.
**Steps:**
1. Type „hafer“ → tap „Haferflocken“.
2. Amount form: set Menge 60, Einheit g; **Eintragen**.
**Expected:**
- Default amount is „1“ × „Esslöffel (10 g)“ (first portion), because the product has portions; values update while typing.
- 60 g → „222 kcal“; toast „Haferflocken eingetragen“ with **Rückgängig**; entry in the dialog's meal at the current time.
- Server: grams 60.0, kcal 222.0.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_enter_a_product_from_the_search`, `nutrition_tracker/tests/test_api.py::test_entry_copies_the_values_of_the_amount`

### NT-ADD-003 — Undo a new entry
**Priority:** P1   **Type:** Functional
**Preconditions:** none
**Steps:**
1. Enter any product; tap **Rückgängig** in the toast.
**Expected:**
- Entry removed from the day and the sums; server row marked deleted.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_new_entry_can_be_undone`

### NT-ADD-004 — Units: ml, portion, piece, package
**Priority:** P1   **Type:** Functional
**Preconditions:** Skyr (package 450 g), Apfel (piece weight), Haferflocken (portion).
**Steps:**
1. Enter Skyr 1 × „Packung (450 g)“; Apfel 2 × „Stück (… g)“; Haferflocken 3 × „Esslöffel (10 g)“; Skyr 200 ml.
**Expected:**
- Skyr package: 450 g → 283,5 kcal (shown rounded 284); row „1 Packung (450 g)“.
- Apfel: grams = 2 × piece weight; row „2 Stück (<g> g)“.
- Haferflocken: „3 × Esslöffel (30 g)“, 111 kcal.
- Skyr 200 ml counted as 200 g (ml = g), row „200 ml“.
- Only units the product has weights for are offered.
**Automated:** `nutrition_tracker/tests/test_api.py::test_units_portion_piece_and_package`, `nutrition_tracker/tests/test_ui.py::test_portions_in_the_amount_form`

### NT-ADD-005 — Product without kcal cannot be entered
**Priority:** P2   **Type:** Negative
**Preconditions:** „Brot“ without kcal.
**Steps:**
1. Search „Brot“ (row shows „ohne kcal“); pick it; Menge 50, Einheit ml, another Uhrzeit and Mahlzeit; **Eintragen** (or Enter in Menge).
2. Double-tap **Produkt bearbeiten**; enter kcal 250; **Speichern**; **Eintragen**.
3. Pick a product without kcal again; delete it on another device; tap **Produkt bearbeiten**.
**Expected:**
- Step 1: the form says „Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“; **Eintragen** is disabled; nothing is sent.
- Step 2: the product form opens once; back in the amount form Menge, Einheit, Uhrzeit and Mahlzeit are as typed, the values show 125 kcal; the entry is saved.
- Step 3: the form says „„Brot“ gibt es nicht mehr. Bitte ein anderes Lebensmittel wählen.“; **Produkt bearbeiten** is gone.
**Automated:** `nutrition_tracker/tests/test_api.py::test_product_without_kcal_cannot_be_entered`, `nutrition_tracker/tests/test_ui.py::test_a_product_without_kcal_is_not_entered_until_completed`, `test_produkt_bearbeiten_twice_loads_the_product_once`, `test_produkt_bearbeiten_for_a_deleted_product_says_it_is_gone`, `test_a_kept_portion_deleted_in_the_product_falls_back_to_the_default_amount`

### NT-ADD-006 — Invalid amounts in the amount form
**Priority:** P2   **Type:** Negative
**Preconditions:** Any product picked.
**Steps:**
1. Menge empty / „0“ / „-1“ / „x“ → **Eintragen**.
2. Menge „1.500“ (g) and „1,5“.
**Expected:**
- Step 1: „Bitte eine Menge eingeben.“ (form stays open, nothing sent).
- Step 2: „1.500“ is read as 1500 g; „1,5“ as 1,5.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_js_amounts_slots_and_search`

### NT-ADD-007 — Search ranking, umlauts, plurals, other names
**Priority:** P2   **Type:** Functional
**Preconditions:** General foods present; Anna entered „Tomate“ 3 times.
**Steps:**
1. Search „Tomaten“, „karotte“, „Porree“, „möhre“, „MÖHRE“.
2. Search „to“ (Anna eats Tomate often).
**Expected:**
- „Tomaten“ finds „Tomate“ (plural ending removed, at least 4 letters left); „Karotte“/„möhre“ find „Möhre/Karotte“; case and umlauts fold.
- Products Anna entered most come first, then names that equal/start with the word; max 30 results.
- General foods are marked „· allgemein“ in the row.
**Automated:** `nutrition_tracker/tests/test_api.py::test_product_search_matches_every_word_and_umlauts`, `test_product_search_puts_what_the_person_eats_first`, `test_general_foods_are_products_that_start_with_the_word_first`

### NT-ADD-008 — General food is entered by the piece
**Priority:** P2   **Type:** Functional
**Preconditions:** „Apfel“ general food with piece weight; never entered by Anna.
**Steps:**
1. Search „Apfel“ → pick it.
**Expected:**
- Amount defaults to „1“ and „Stück (<g> g)“; **Eintragen** enters one apple.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_general_foods_are_found_and_entered_by_the_piece`

### NT-ADD-009 — „Kürzlich eingetragen“ per meal, the other meals below, and **+** again
**Priority:** P1   **Type:** Functional
**Preconditions:** Anna entered Haferflocken 3 × Esslöffel at Frühstück yesterday, Skyr at Abend; nothing at Mittag.
**Steps:**
1. Open the dialog for Frühstück with empty search.
2. Tap **+** („Noch einmal eintragen“) next to Haferflocken.
3. Open the dialog for Abend; tap **+** next to Haferflocken under „Kürzlich eingetragen · andere Mahlzeiten“, then **Rückgängig**.
4. Open the dialog for Mittag.
**Expected:**
- Frühstück shows „Kürzlich eingetragen · Frühstück“ with Haferflocken and „3 × Esslöffel“; below it „Kürzlich eingetragen · andere Mahlzeiten“ with Skyr and its amount and a **+**; „Zuletzt gesucht“ comes last.
- **+** enters it immediately (no form) with the same amount, now, in Frühstück; toast „Haferflocken eingetragen“ with **Rückgängig**.
- Abend lists Skyr in its own section and Haferflocken under „andere Mahlzeiten“ (not twice). **+** there enters 3 × Esslöffel **at Abend** (not Frühstück); **Rückgängig** removes it again.
- Mittag shows only „Kürzlich eingetragen · andere Mahlzeiten“ (Haferflocken, Skyr, latest first) and „Zuletzt gesucht“; „Suche ein Lebensmittel oder scanne einen Strichcode.“ only shows when all three lists are empty.
- At most 20 items in the meal's own section and 10 under „andere Mahlzeiten“, most recent first.
**Automated:** `nutrition_tracker/tests/test_api.py::test_recent_per_slot_with_last_amount`, `nutrition_tracker/tests/test_api.py::test_recent_lists_the_other_meals_below_the_slots_own`, `nutrition_tracker/tests/test_api.py::test_recent_others_are_at_most_ten_after_leaving_out_the_slots_own`, `nutrition_tracker/tests/test_ui.py::test_recipe_from_the_add_dialog_and_again_from_recent`, `nutrition_tracker/tests/test_ui.py::test_recently_entered_at_other_meals_in_the_add_dialog`, `nutrition_tracker/tests/test_ui.py::test_plus_on_an_item_of_another_meal_enters_it_in_the_dialogs_meal`

### NT-ADD-010 — „Zuletzt gesucht“ keeps the last ten
**Priority:** P3   **Type:** Functional
**Preconditions:** none
**Steps:**
1. Pick 11 different products from search results (not from recent).
2. Open the dialog with empty search.
**Expected:**
- „Zuletzt gesucht“ shows the last 10, most recent first; the first one picked is gone.
**Automated:** `nutrition_tracker/tests/test_api.py::test_last_searched_keeps_the_latest_ten`

### NT-ADD-011 — Favourites: add, list, remove
**Priority:** P2   **Type:** Functional
**Preconditions:** none
**Steps:**
1. Pick Skyr; tap the heart „Favorit“ in the amount form header.
2. Close; open tab **Favoriten**; type „sky“.
3. Pick Skyr again; tap the heart again.
**Expected:**
- Toast „Zu den Favoriten hinzugefügt“; heart filled (`aria-pressed="true"`).
- Favoriten lists favourite recipes first, then products by name; filter works on name and brand; no match → „Kein Favorit gefunden.“
- Removing: toast „Aus den Favoriten entfernt“.
- Editing an existing entry shows no heart.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_favorites`, `nutrition_tracker/tests/test_api.py::test_favorites_are_per_person`

### NT-ADD-012 — Favourite toggle failure leaves the heart unchanged
**Priority:** P3   **Type:** Negative
**Preconditions:** Online, then HA stopped/connection cut just before tapping.
**Steps:**
1. Tap the heart.
**Expected:**
- Heart stays as it was; an error toast; tapping again works once the connection is back.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_failed_requests_leave_the_heart_and_buttons_as_they_were`

### NT-ADD-013 — Quick entry
**Priority:** P1   **Type:** Functional
**Preconditions:** none
**Steps:**
1. Add dialog → **Schnelleintrag (nur kcal)**.
2. „Was?“ „Stück Kuchen“, kcal 350, Fett 18; leave KH and Eiweiß empty; **Eintragen**.
**Expected:**
- Toast „Stück Kuchen eingetragen“ with **Rückgängig**; row „Schnelleintrag · <time>“, 350 kcal, quick icon instead of a picture.
- Day sums count missing macros as 0.
**Automated:** `nutrition_tracker/tests/test_api.py::test_quick_entry`, `nutrition_tracker/tests/test_ui.py::test_quick_entry_edit_and_delete_with_undo`

### NT-ADD-014 — Quick entry validation
**Priority:** P2   **Type:** Negative
**Preconditions:** Quick form open.
**Steps:**
1. Empty „Was?“, kcal 100 → **Eintragen**; name „X“, kcal empty.
2. kcal „-5“; kcal „abc“.
3. kcal 0 → **Eintragen**.
4. kcal 25000 → **Eintragen** (online).
**Expected:**
- 1: „Bitte angeben, was es war, und die kcal.“
- 2: „kcal und Nährwerte müssen Zahlen sein.“
- 3: accepted (0 kcal allowed).
- 4: toast „Nicht gespeichert: Ungültige Eingabe: kcal“ (server max 20000).
**Automated:** none (manual only)

### NT-ADD-015 — Unicode and markup in names
**Priority:** P2   **Type:** Security
**Preconditions:** none
**Steps:**
1. Quick entry „<img src=x onerror=alert(1)> Crème brûlée 🍮“, 300 kcal.
**Expected:**
- Name shown literally (escaped) in diary, recent list and toast; no script runs; umlauts/emoji intact. Names longer than 200 characters can't be typed (maxlength 200).
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_js_escaping_covers_single_quotes`

### NT-ADD-016 — Open Food Facts search starts by itself when few own products match
**Priority:** P2   **Type:** Integration
**Preconditions:** Online with internet; search term with < 5 own + BLS matches, e.g. „Ehrmann Skyr“.
**Steps:**
1. Type the term and pause.
**Expected:**
- „Suche bei Open Food Facts …“ appears after ~1,2 s; then section „Open Food Facts“ with drafts („<kcal> kcal / 100 g · <quantity>“); products whose EAN is already own aren't repeated.
- With ≥ 5 own/BLS matches, no automatic search; the chip **Bei Open Food Facts suchen** searches on tap.
- No results: „Open Food Facts kennt dazu nichts mit Nährwerten.“
**Automated:** `nutrition_tracker/tests/test_ui.py::test_open_food_facts_waits_for_a_tap_when_enough_own_products_match`, `nutrition_tracker/tests/test_api.py::test_open_food_facts_search_returns_drafts`

### NT-ADD-017 — Pick an Open Food Facts result
**Priority:** P2   **Type:** Integration
**Preconditions:** OFF results shown.
**Steps:**
1. Tap a result; enter 150 g.
2. Search and pick the same result again.
**Expected:**
- The product is saved once (source Open Food Facts, with picture from openfoodfacts.org if it is a JPEG) and the amount form opens; a picture that takes longer than 1.5 s is added afterwards if it arrives within 25 s (feature 0007), and is there the next time the page is loaded; it now appears under own products and in „Zuletzt gesucht“.
- Second pick reuses the saved product (no duplicate EAN).
**Automated:** `nutrition_tracker/tests/test_api.py::test_picking_an_open_food_facts_result_saves_it_once`, `test_a_pick_is_saved_from_the_search_result`, `test_a_pick_with_a_slow_picture_is_saved_without_it`, `test_a_late_picture_reaches_the_entries_and_recipes_saved_meanwhile`, `nutrition_tracker/tests/test_ui.py::test_open_food_facts_search_saves_the_picked_product`

### NT-ADD-018 — Open Food Facts rate limit and outage
**Priority:** P2   **Type:** Negative
**Preconditions:** Online.
**Steps:**
1. Trigger more than 10 OFF searches within a minute (tap **Bei Open Food Facts suchen** with different words).
2. Block internet access of the HA host; search again.
**Expected:**
- Step 1: the list shows „Open Food Facts: gerade zu viele Suchen.“ with the chip to retry; it works again after the minute. (API: 429 „Open Food Facts erlaubt nur 10 Suchen pro Minute. Bitte in N s noch einmal versuchen.“; automatic searches use at most 6, leaving some for a tap; identical searches within 15 min are cached.)
- Step 2: „Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen.“
**Automated:** `nutrition_tracker/tests/test_api.py::test_too_many_open_food_facts_searches_answer_429`, `nutrition_tracker/tests/test_off.py::test_searches_the_app_starts_leave_some_for_a_tap`, `nutrition_tracker/tests/test_products.py::test_search_off_reports_a_failure_in_german`

### NT-ADD-019 — Barcode by typed EAN: own product, OFF draft, invalid
**Priority:** P1   **Type:** Functional
**Preconditions:** Skyr has an EAN; a known OFF EAN not yet own.
**Steps:**
1. Add dialog → barcode icon „Strichcode scannen“ → type Skyr's EAN → **Suchen**.
2. Repeat with the OFF EAN.
3. Type „1234567890123“ (bad check digit) and „12345“.
**Expected:**
- 1: amount form for Skyr opens directly.
- 2: „Neues Produkt“ form with notice „Von Open Food Facts. Bitte prüfen und mit der Packung vergleichen.“; **Speichern und weiter** saves and opens the amount form.
- 3: „Die Nummer stimmt nicht. Bitte die Ziffern unter dem Strichcode prüfen (8, 12, 13 oder 14 Stellen).“ (API: 400 „Ungültige EAN-Nummer. Bitte die Ziffern unter dem Strichcode prüfen.“)
**Automated:** `nutrition_tracker/tests/test_api.py::test_lookup_prefers_own_product_then_open_food_facts`, `test_invalid_ean_is_refused_in_german`

### NT-ADD-020 — Live barcode scan (camera)
**Priority:** P2   **Type:** Functional
**Preconditions:** **Camera**; Android Chrome / Companion app, HA over https.
**Steps:**
1. Open the scanner; hold a product barcode in front of the camera.
2. Switch to another app and back while the scanner is open; close the scanner.
**Expected:**
- „Strichcode vor die Kamera halten.“; the code is detected within a few seconds, „<EAN> wird gesucht …“, then the product/draft.
- Camera stops in the background and restarts on return; closing stops the camera (indicator off).
**Automated:** none (manual only)

### NT-ADD-021 — No live scan: http, unsupported browser, camera denied
**Priority:** P2   **Type:** Negative
**Preconditions:** **Camera**; (a) Companion app on http internal URL, (b) iPhone Safari, (c) camera permission denied.
**Steps:**
1. Open the scanner in each setup.
**Expected:**
- (a) „Live scannen geht nur, wenn Home Assistant über https geöffnet ist (z. B. über die Adresse von unterwegs). Foto vom Strichcode aufnehmen oder Nummer eintippen.“
- (b) „Dieses Gerät kann Strichcodes nicht live lesen. Foto vom Strichcode aufnehmen oder Nummer eintippen.“
- (c) „Die Kamera ist nicht freigegeben (Einstellungen der App bzw. des Browsers). Foto vom Strichcode aufnehmen oder Nummer eintippen.“
- Button „Strichcode fotografieren“ / „Foto vom Strichcode“ and the EAN field remain usable.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_scanner_says_why_the_camera_is_missing`

### NT-ADD-022 — Barcode photo read by Claude
**Priority:** P2   **Type:** Integration
**Preconditions:** **Real Anthropic key**; browser without BarcodeDetector (iPhone).
**Steps:**
1. Scanner → „Strichcode fotografieren“ → photo of a sharp barcode.
2. Repeat with a photo without any barcode.
**Expected:**
- 1: „Strichcode wird gelesen …“, then the lookup continues with the read EAN.
- 2: „Kein Strichcode zu erkennen. Bitte die Nummer eintippen.“
- Each attempt counts as one Claude action (see NT-ADD-026) and appears under KI-Nutzung.
**Automated:** none (manual only; model replaced in tests)

### NT-ADD-023 — Unknown barcode: package photos read into a product
**Priority:** P1   **Type:** Integration
**Preconditions:** **Real Anthropic key**, **camera**; a valid EAN unknown to OFF.
**Steps:**
1. Type the unknown EAN → dialog „Unbekanntes Produkt“ („Open Food Facts kennt <EAN> nicht. …“).
2. Tap **Fotos auslesen** without photos.
3. Take „Vorderseite“ and „Nährwerttabelle“ → **Fotos auslesen**.
4. Check the form, **Speichern und weiter**, enter 100 g.
**Expected:**
- 2: „Bitte zuerst mindestens ein Foto aufnehmen.“
- 3: buttons change to „Vorderseite aufgenommen“ / „Nährwerttabelle aufgenommen“; „Fotos werden gelesen …“; form „Neues Produkt“ with notice „Von den Fotos gelesen. Bitte prüfen und mit der Packung vergleichen.“, EAN prefilled, front photo as picture, values per 100 g (kJ-only labels converted with 4,184).
- 4: product saved with source „von Fotos“; entry created.
- Photos with no product: „Auf den Fotos ist kein Produkt zu erkennen.“
**Automated:** partial: `nutrition_tracker/tests/test_api.py::test_photos_are_read_into_a_draft`

### NT-ADD-024 — Unknown barcode entered by hand
**Priority:** P2   **Type:** Functional
**Preconditions:** Unknown EAN dialog open.
**Steps:**
1. **Von Hand eingeben**; name „Testriegel“, kcal 450; **Speichern und weiter**.
**Expected:**
- Product saved with the EAN and source „eigene Angaben“; amount form opens.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_product_by_hand_with_a_portion`

### NT-ADD-025 — Estimate a generic food
**Priority:** P2   **Type:** Integration
**Preconditions:** **Real Anthropic key**.
**Steps:**
1. Search „Kartoffeln, gekocht mit Butter“ → chip „„…“ allgemein schätzen“.
2. Review the form; **Speichern und weiter**; enter 200 g.
3. Estimate „Auto“.
**Expected:**
- Chip text becomes „Werte werden geschätzt …“; form „Neues Produkt“ with notice „Typische Werte, vom Modell geschätzt. Bitte prüfen.“, up to 3 portions, piece weight if applicable.
- Saved product is marked „geschätzt“ in search rows.
- 3: „Für „Auto“ lassen sich keine Werte schätzen.“; the chip disappears.
- Without API key the chip is not shown at all.
**Automated:** `nutrition_tracker/tests/test_api.py::test_estimated_generic_food`, `test_estimate_of_something_unknown`, `test_without_api_key_the_model_is_not_called`

### NT-ADD-026 — Claude limits per person
**Priority:** P2   **Type:** Negative
**Preconditions:** **Real Anthropic key**; `claude_daily_limit: 3` in the add-on options.
**Steps:**
1. As Anna run 3 estimates, then a 4th.
2. As Ben run one estimate.
3. Set limit 50; as Anna fire 11 estimates within a minute.
**Expected:**
- 1: 4th answers „Für heute sind die 3 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“
- 2: Ben is not affected (per person).
- 3: 11th: „Zu viele Anfragen an Claude in kurzer Zeit. Bitte eine Minute warten.“
**Automated:** `nutrition_tracker/tests/test_api.py::test_claude_actions_are_capped_per_person`, `nutrition_tracker/tests/test_claude.py::test_actions_per_minute_are_limited_per_person`

### NT-ADD-027 — Unknown barcode while offline is parked
**Priority:** P2   **Type:** Functional
**Preconditions:** App open, then offline; an EAN not in the phone's copy.
**Steps:**
1. Scanner → type the EAN → dialog „Unbekanntes Produkt“; Menge (g) 150 → **Merken**.
2. Go online.
**Expected:**
- Toast „Gemerkt, wird mit Verbindung eingetragen“; the meal shows „Unbekanntes Produkt · EAN … · 150 g“ with „? kcal“ and „Wird ergänzt, sobald Home Assistant erreichbar ist“.
- Online: looked up at Open Food Facts and entered; if OFF doesn't know it, the row says „Nicht gefunden: antippen zum Anlegen“ and opens the photo dialog. **Verwerfen** removes it with **Rückgängig**.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_unknown_barcode_offline_is_entered_later`

### NT-ADD-028 — Offline search uses only the phone's copy
**Priority:** P2   **Type:** Functional
**Preconditions:** App opened online once, then offline.
**Steps:**
1. Search „Hafer“ and a term only OFF/BLS would know.
**Expected:**
- Own products and recipes from the phone are found; note „Ohne Verbindung: nur Produkte und Rezepte, die schon auf dem Handy sind.“; no BLS section, no OFF chip, no estimate chip errors.
- Entering works and is queued (small clock icon), sent later.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_offline_entry_is_kept_and_sent_later`

### NT-ADD-029 — Tabs and back gesture in the add dialog
**Priority:** P2   **Type:** UX
**Preconditions:** Phone.
**Steps:**
1. Open the dialog, switch Suche → Favoriten → Rezepte quickly while typing.
2. Pick a product (amount form), then use back twice.
**Expected:**
- The selected tab is marked (`aria-pressed`/selected state); results never show under the wrong tab after a slow answer.
- Back closes the open sheet without saving and returns to the diary; no extra history entries remain.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_the_add_dialog_choice_says_which_is_selected`, `test_the_back_gesture_closes_the_add_dialog_and_subpages`

### NT-ADD-030 — Amount form on a phone (390 px)
**Priority:** P3   **Type:** UX
**Preconditions:** 390 × 844 viewport, on-screen keyboard.
**Steps:**
1. Pick a product with a long name and brand; the amount field is preselected.
2. Press the keyboard's „done“ key.
**Expected:**
- Menge has a decimal keyboard and its text is selected; Enter/„done“ saves (same as **Eintragen**); sticky action buttons stay visible above the keyboard.
**Automated:** partial: `nutrition_tracker/tests/test_frontend.py::test_inputs_that_act_on_enter_label_the_key`

### NT-ADD-031 — „andere Mahlzeiten“ on a phone, with recipes and the Essensplaner
**Priority:** P2   **Type:** Functional
**Preconditions:** Phone (390 px) in the HA Companion app. Anna has entered at least 20 different items at Frühstück and more than 10 at Mittag and Abend, among them an own recipe and an Essensplaner recipe (via „Gegessen?“) at Mittag.
**Steps:**
1. Open the dialog for Frühstück with empty search and scroll through it.
2. Tap **+** next to the own recipe, then next to the Essensplaner recipe under „andere Mahlzeiten“.
3. Stop the Essensplaner add-on; open the dialog for Frühstück again and tap **+** next to the Essensplaner recipe.
4. **Rezepte** → **Rezept hinzufügen** → **Zutat suchen** with empty search.
**Expected:**
- Up to 20 rows in „Kürzlich eingetragen · Frühstück“, then up to 10 under „Kürzlich eingetragen · andere Mahlzeiten“; thumbnails load, the list scrolls smoothly, the meal's own section is first without scrolling.
- Both recipes are entered at Frühstück with their last amount (portions); toasts „<Name> eingetragen“.
- With the Essensplaner stopped the Essensplaner recipe still shows (from the entry's copy); **+** behaves as it does today for the meal's own section (no new error text, nothing lost).
- In the recipe editor: one heading „Kürzlich eingetragen“ with the products of all meals, no recipes, no **+**; tapping one adds it as an ingredient.
**Automated:** partial: `nutrition_tracker/tests/test_recipes.py::test_recent_others_list_recipes_with_their_last_amount`, `nutrition_tracker/tests/test_planner.py::test_an_essensplaner_recipe_of_another_meal_is_in_the_others`, `nutrition_tracker/tests/test_ui.py::test_recently_entered_products_when_picking_an_ingredient`

### NT-ADD-032 — Picking an Open Food Facts result on a slow connection (features 0006, 0007)
**Priority:** P2   **Type:** UX
**Preconditions:** Real HA install with internet; phone on a weak mobile connection; a product not on the phone yet.
**Steps:**
1. „Frühstück eintragen“ → search its brand → tap the Open Food Facts result.
2. Enter it; if the form showed the first letter instead of a picture, wait 25 s, open the Übersicht and the Tagebuch again.
3. Search another product, then cut off the add-on's internet (Open Food Facts out of reach) and tap the result.
4. Still without internet, search another brand.
**Expected:**
- The tapped row shows a spinner after a moment and stays at full brightness until the amount form opens, within about 3 s of the add-on getting the tap; tapping it again does nothing. „Keine Verbindung zu Home Assistant“ doesn't appear while HA can be reached.
- 2: the entry shows the picture, without having been changed.
- 3: the product is saved from the search result, without a picture (it keeps the first letter; „Foto“ in the product form adds one).
- 4: „Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen.“ and the chip to search again.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_picking_an_open_food_facts_result_shows_that_it_loads`, `test_a_failed_open_food_facts_pick_leaves_the_row_usable`, `test_picking_with_a_slow_picture_goes_on_with_the_placeholder` (stubbed)

### NT-ADD-033 — What the search lists against the product itself (feature 0007)
**Priority:** P2   **Type:** Integration
**Preconditions:** Internet access to the real Open Food Facts; about 10 branded products that aren't saved yet. At most 10 searches and 15 product reads a minute.
**Steps:**
1. Search each product in „Eintragen“, tap its Open Food Facts result, close the amount form and note whether it opened with a picture and how long the tap took.
2. Compare each saved product (**Profil** → **Produkte und Nährwerte**) with its page on openfoodfacts.org: name, brand, quantity, package weight, portion, values, picture.
**Expected:**
- The saved products have what the page has. If the picture or the portion is often missing, the search answers less than a product read, and its drafts shouldn't be kept for the pick.
- Most forms open with the picture. If most show the first letter first, the wait for the picture (1.5 s) is too short.
**Automated:** none (manual only)
