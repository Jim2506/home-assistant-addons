# Ernährungstagebuch: Own recipes

**Scope:** The **Rezepte** tab (`views/recipes.js`, shared `recipe-form.js`), `routes/recipes.py`, `recipes.py`, `nutrition.recipe_out`: creating and editing recipes from products, items without product („Ohne Produkt“), servings and cooked weight („Gewicht fertig“), photo, deleting, values per portion and per 100 g; entering a recipe in portions or grams, „Zutaten einzeln eintragen“; sharing („Nur ich“, „Alle in diesem Home Assistant“, „Bestimmte Personen“), „Als eigenes Rezept kopieren“, recipe favourites; how entries and recipes react when products or recipes change. Essensplaner recipes in the tracker are touched only where they share the flows.

**Preconditions / test data**
- Persons Anna and Ben (Ben has opened the tracker at least once, so he is listed for sharing); a third person Carla also opened it.
- Products: „Milch 1,5 %“ 47 kcal/100 g (E 3.4, KH 4.9, F 1.5); „Proteinpulver“ 380 kcal/100 g with portion „Messlöffel“ 30 g; „Nudeln“ 350 kcal/100 g; „Tomatensoße“ 50 kcal/100 g.
- Limits (models.py): name 1–200 chars; servings > 0 and ≤ 100; Gewicht fertig > 0 and ≤ 100000 g; 1–100 items; item amount > 0 and ≤ 100000; photo JPEG ≤ 5 MB.

### NT-REC-001 — Create a one-portion recipe
**Priority:** P1   **Type:** Functional
**Preconditions:** none
**Steps:**
1. **Rezepte** → **+** („Rezept hinzufügen“).
2. Name „Milch mit Proteinpulver“, Portionen 1.
3. **Zutat suchen** → Milch → 300 g; **Zutat suchen** → Proteinpulver → 1 × „Messlöffel (30 g)“.
4. **Speichern**.
**Expected:**
- Live values: Milch „141 kcal“, Pulver „114 kcal“, sum „255 kcal“, „255 kcal pro Portion“.
- Toast „Rezept gespeichert“; the recipe view opens: „255 kcal“, „pro Portion (330 g) · Fett … · KH … · Eiweiß … g“, „1 Portion, zusammen 330 g und 255 kcal.“, share note „Nur für dich“.
- In the list under „Meine Rezepte“: „255 kcal / Portion · Nur für dich“.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipe_values_per_portion_and_per_100_g`, `nutrition_tracker/tests/test_ui.py::test_create_share_and_enter_a_recipe`

### NT-REC-002 — Servings and cooked weight
**Priority:** P1   **Type:** Functional
**Preconditions:** none
**Steps:**
1. New recipe „Nudelauflauf“: Nudeln 500 g (1750 kcal), Tomatensoße 700 g (350 kcal); Portionen 5; save.
2. Edit: „Gewicht fertig (g)“ 1500; save.
**Expected:**
- Step 1: 2100 kcal total, 1200 g, 420 kcal per portion, portion 240 g.
- Step 2: still 420 kcal per portion, portion now 300 g, „zusammen 1500 g (fertig gewogen)“; per 100 g = 140 kcal (was 175).
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_servings_and_cooked_weight`

### NT-REC-003 — Enter a recipe in portions and in grams
**Priority:** P1   **Type:** Functional
**Preconditions:** „Nudelauflauf“ with Gewicht fertig 1500 g, 5 portions; Tagebuch on today.
**Steps:**
1. Open the recipe → **Eintragen**; Menge 1, Einheit „Portion (300 g)“ → **Eintragen**.
2. Again with 450 g.
3. From the add dialog tab **Rezepte** pick it.
**Expected:**
- Units offered: g and „Portion (300 g)“ (no ml).
- 1 Portion = 420 kcal; 450 g = 630 kcal (per-100 g of the finished dish).
- The entry goes into the day selected in **Tagebuch**, meal by the current time (other days: 12:00); toast „Nudelauflauf eingetragen · <Tag>“ when not on the Tagebuch tab, with **Rückgängig**.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_enter_portions_or_grams_of_a_recipe`, `nutrition_tracker/tests/test_ui.py::test_recipe_from_the_add_dialog_and_again_from_recent`

### NT-REC-004 — Item without product
**Priority:** P2   **Type:** Functional
**Preconditions:** Editing „Nudelauflauf“.
**Steps:**
1. **Ohne Produkt** → name „Olivenöl (1 EL)“, amount 2, kcal 90 → save.
**Expected:**
- Item counts 180 kcal (2 × 90) but 0 g: total kcal +180, recipe weight unchanged (or fertig weight used).
- In the recipe view: „2 × · ohne Produkt“.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_a_recipe_item_without_product`, `nutrition_tracker/tests/test_ui.py::test_a_recipe_with_a_picture_and_an_item_without_product`

### NT-REC-005 — Recipe made only of items without product
**Priority:** P3   **Type:** Edge case
**Preconditions:** none
**Steps:**
1. New recipe „Kaffee mit Zucker“, Portionen 1, only **Ohne Produkt** items („Zucker“ 2 × 20 kcal); save.
2. Open it, **Eintragen**.
**Expected:**
- Saved, 40 kcal per portion; it can only be entered in portions (single unit „Portion“).
- The recipe view shows the weight line without a usable gram value.
**Automated:** none (manual only)
**Note:** Likely cosmetic bug: `views/recipes.js:76` renders „pro Portion (${num(r.portion_grams)} g)“; with no weight `portion_grams` is null, so it reads „pro Portion ( g)“, and the summary line says „zusammen 0 g“.

### NT-REC-006 — Editor validation
**Priority:** P2   **Type:** Negative
**Preconditions:** New recipe editor.
**Steps:**
1. **Speichern** without name.
2. Name set, Portionen „0“ / empty.
3. Gewicht fertig „abc“ / „0“.
4. No items.
5. Item amount empty; item without product with empty name or kcal.
6. Portionen 101 (server).
**Expected:**
- 1: „Bitte einen Namen angeben.“ 2: „Bitte die Zahl der Portionen angeben.“ 3: „Das Gewicht muss eine Zahl sein.“ 4: „Bitte mindestens eine Zutat hinzufügen.“ 5: „Bitte bei jeder Zutat eine Menge angeben.“ / „Bitte bei jeder Zutat ohne Produkt Name und kcal angeben.“ 6: „Ungültige Eingabe: Portionen“.
- Live summary shows „Bitte die Portionen angeben.“ while Portionen is invalid; „Noch keine Zutaten.“ without items.
**Automated:** partial: `nutrition_tracker/tests/test_recipes.py::test_recipe_needs_items_with_kcal_and_known_units`

### NT-REC-007 — Product without kcal or with unknown unit as ingredient
**Priority:** P2   **Type:** Negative
**Preconditions:** Product „Brot“ without kcal.
**Steps:**
1. Add „Brot“ as an ingredient; **Speichern**.
**Expected:**
- Row note „ohne kcal“; saving answers „Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“; for a unit without weight: „Für „<Name>“ ist für diese Einheit kein Gewicht bekannt.“
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipe_needs_items_with_kcal_and_known_units`

### NT-REC-008 — Ingredient by barcode scan
**Priority:** P2   **Type:** Functional
**Preconditions:** Online; an EAN of an own product and one OFF-only.
**Steps:**
1. Editor → **Scannen** → type the own EAN.
2. **Scannen** → OFF-only EAN → **Speichern und weiter**.
3. **Scannen** → **Abbrechen**.
**Expected:**
- 1–2: the editor reopens with the product added (default 1 × first portion, else 100 g); typed name/servings kept.
- 3: back in the editor unchanged.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_new_recipe_without_a_stand_in_picture_and_an_ingredient_by_barcode`

### NT-REC-009 — Ingredient picker hides recipes and quick entry
**Priority:** P3   **Type:** UX
**Preconditions:** Editor open.
**Steps:**
1. **Zutat suchen**.
2. Tap the back arrow „Zurück“.
**Expected:**
- Sheet „Zutat hinzufügen“ with tabs Suche and Favoriten only; no „Kürzlich eingetragen“, no recipes, no „Schnelleintrag“.
- Back returns to the editor with the typed data.
**Automated:** none (manual only)

### NT-REC-010 — Recipe photo add, replace, remove
**Priority:** P2   **Type:** Functional
**Preconditions:** A JPEG and a PNG.
**Steps:**
1. Editor → **Foto** → JPEG → save; enter it once in the diary.
2. Edit → **Entfernen** → save.
**Expected:**
- 1: picture in list, recipe view and the diary entry.
- 2: no preview tile (no stand-in) in the editor; list without picture.
- A PNG/oversized photo: „Das Foto muss ein JPEG-Bild sein.“ / „Das Foto ist zu groß (höchstens 5 MB).“
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_a_recipe_has_a_picture_that_entries_copies_and_backups_keep`, `nutrition_tracker/tests/test_ui.py::test_a_recipe_with_a_picture_and_an_item_without_product`

### NT-REC-011 — Delete a recipe
**Priority:** P1   **Type:** Functional
**Preconditions:** Recipe shared with Ben, entered once by Anna and once by Ben, favourite of Ben.
**Steps:**
1. Anna: recipe → pencil „Bearbeiten“ → **Löschen**; confirm „„<Name>“ löschen? Eingetragenes bleibt im Tagebuch. Wer es geteilt bekommen hat, sieht es dann nicht mehr.“
**Expected:**
- Toast „Rezept gelöscht“; gone for Anna and Ben (lists and favourites).
- Both diary entries keep name and values; their picture is removed; they can still be edited by amount.
- Unshared recipe: the question lacks the second sentence.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_entries_keep_values_when_the_recipe_changes_unshares_or_is_deleted`

### NT-REC-012 — Recipes are private by default
**Priority:** P1   **Type:** Security
**Preconditions:** Anna's new recipe.
**Steps:**
1. As Ben open **Rezepte**, the add dialog's Rezepte tab, and search the name.
**Expected:**
- Not visible anywhere; `api/recipes/<id>` → 404 „Rezept nicht gefunden“.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipes_are_private_by_default`

### NT-REC-013 — Share with everyone
**Priority:** P1   **Type:** Functional
**Preconditions:** Anna's recipe.
**Steps:**
1. Anna: recipe → **Teilen** → „Alle in diesem Home Assistant“ → **Speichern**.
2. Ben: **Rezepte**; open it.
3. A new HA user Dora opens the tracker for the first time.
**Expected:**
- Toast „Geteilt“; Anna's list note „Geteilt mit allen“.
- Ben: under „Mit mir geteilt“ with „von Anna“; view shows heart and **Als eigenes Rezept kopieren**, no pencil, no **Teilen**.
- Dora also sees it.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_share_with_everyone_shows_creator_and_only_creator_edits`

### NT-REC-014 — Share with chosen persons and unshare
**Priority:** P1   **Type:** Security
**Preconditions:** Anna's recipe; Ben and Carla known.
**Steps:**
1. **Teilen** → „Bestimmte Personen“ → tick Ben → **Speichern**.
2. Carla opens **Rezepte**.
3. **Teilen** → „Nur ich“ → **Speichern**.
**Expected:**
- 1: note „Geteilt mit 1 Person“; Ben sees it, Carla doesn't.
- 3: toast „Nur noch für dich“; Ben no longer sees it; his earlier entries keep their values.
- „Bestimmte Personen“ with nobody ticked: „Bitte mindestens eine Person wählen.“
- If nobody else ever opened the tracker the option is disabled with „Noch hat niemand sonst das Ernährungstagebuch geöffnet.“
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_share_with_chosen_persons_and_unshare`

### NT-REC-015 — Only the creator can change a shared recipe (API)
**Priority:** P1   **Type:** Security
**Preconditions:** Recipe of Anna shared with Ben; API client as Ben.
**Steps:**
1. `PUT api/recipes/<id>`, `DELETE api/recipes/<id>`, `PUT api/recipes/<id>/sharing` as Ben.
2. `PUT api/recipes/<id>/sharing` as Anna with `persons: ["unknown-id"]`.
**Expected:**
- 1: each 403 „Nur Anna kann dieses Rezept ändern.“; recipe unchanged.
- 2: 400 „Unbekannte Person.“; sharing with her own id is ignored.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_share_with_everyone_shows_creator_and_only_creator_edits`

### NT-REC-016 — Copy a shared recipe as own
**Priority:** P2   **Type:** Functional
**Preconditions:** Ben sees Anna's shared recipe with a photo.
**Steps:**
1. Ben: open it → **Als eigenes Rezept kopieren**.
2. Ben edits the copy (amounts); Anna checks hers.
**Expected:**
- Toast „Als eigenes Rezept kopiert“; the copy opens, same name (no „(Kopie)“ suffix for someone else's recipe), same items and photo, „Nur für dich“, under Ben's „Meine Rezepte“.
- Ben's edits don't affect Anna's recipe. (Copying an own recipe via API adds „ (Kopie)“.)
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_copy_as_own_recipe`

### NT-REC-017 — Recipe favourites per person
**Priority:** P2   **Type:** Functional
**Preconditions:** Shared recipe visible to Anna and Ben.
**Steps:**
1. Ben taps the heart in the recipe view.
2. Ben: add dialog → Favoriten; Anna: same.
**Expected:**
- Toast „Zu den Favoriten hinzugefügt“; Ben's Favoriten list starts with the recipe; Anna's doesn't contain it.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipe_favourites_per_person`

### NT-REC-018 — Entries keep their values when the recipe changes
**Priority:** P1   **Type:** Regression
**Preconditions:** Anna entered 1 Portion „Milch mit Proteinpulver“ (255 kcal).
**Steps:**
1. Edit the recipe: Milch 400 g; save.
2. Check the diary entry; edit its amount to 2.
**Expected:**
- Entry still 255 kcal; after the amount change 510 kcal (scaled from its own copy). New entries use the new values (302 kcal).
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_entries_keep_values_when_the_recipe_changes_unshares_or_is_deleted`

### NT-REC-019 — Recipe follows product changes and deletions
**Priority:** P2   **Type:** Regression
**Preconditions:** Recipe with Milch.
**Steps:**
1. Change Milch to 64 kcal on the products page; open the recipe.
2. Delete product Milch; open and edit the recipe; save without touching that item.
**Expected:**
- 1: item and totals use 64 kcal.
- 2: item shows „· Produkt gelöscht“, keeps its last values; saving keeps it as it is (no „Bitte für jede Zutat ein Produkt wählen.“).
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipe_follows_product_changes_and_keeps_deleted_products`

### NT-REC-020 — Enter the ingredients one by one
**Priority:** P2   **Type:** Functional
**Preconditions:** „Nudelauflauf“ 5 portions (Nudeln 500 g, Tomatensoße 700 g, Olivenöl 2 × 90 kcal).
**Steps:**
1. Recipe → **Zutaten einzeln eintragen**.
2. Change Nudeln to 120 g; remove Tomatensoße with ✕; **Eintragen**.
3. Tap **Rückgängig**.
**Expected:**
- Amounts shown per portion: Nudeln 100 g, Tomatensoße 140 g, Olivenöl 0,4 ×; sum updates live.
- Toast „2 Zutaten eingetragen“; two entries: Nudeln 120 g (product entry, 420 kcal) and a quick entry „Olivenöl (1 EL) (0,4 ×)“ with 36 kcal. Recipe unchanged.
- Undo removes both. Removing all rows: „Keine Zutat mehr übrig.“; an empty amount: „Bitte bei jeder Zutat eine Menge eingeben.“
**Automated:** `nutrition_tracker/tests/test_ui.py::test_enter_a_recipes_ingredients_one_by_one`

### NT-REC-021 — Recipe search and recent recipes
**Priority:** P3   **Type:** Functional
**Preconditions:** Recipes „Käsespätzle“, „Müsli“; Anna entered Müsli at Frühstück.
**Steps:**
1. Rezepte search „kase“, „SPÄTZLE“.
2. Add dialog for Frühstück, empty search.
**Expected:**
- „SPÄTZLE“ finds „Käsespätzle“ (case folding keeps the umlaut); „kase“ finds nothing („Kein Rezept gefunden.“), since „a“ does not match „ä“.
- „Kürzlich eingetragen · Frühstück“ lists Müsli with its last amount; **+** re-enters it. A recipe no longer visible (unshared/deleted) is not listed.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipe_search_folds_umlauts`, `test_recent_lists_recipes_with_their_last_amount`, `test_recent_leaves_out_recipes_no_longer_visible`

### NT-REC-022 — Recipes offline
**Priority:** P2   **Type:** Functional
**Preconditions:** App opened online, then offline.
**Steps:**
1. Open a recipe and **Eintragen**.
2. Try **Teilen**, **Speichern** in the editor, the heart.
**Expected:**
- Recipe opens from the phone's copy; the entry is queued and sent later.
- Changing, sharing, copying and favourites fail with the offline message; the editor's **Speichern** button is enabled again afterwards.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_offline_entry_is_kept_and_sent_later`

### NT-REC-023 — Editor and recipe view on a phone; back gesture
**Priority:** P3   **Type:** UX
**Preconditions:** 390 px; recipe with 12 items.
**Steps:**
1. Open the editor, scroll, change amounts and units; use back.
2. Open recipe view → **Teilen**; use back.
**Expected:**
- Ingredient rows fit (picture, name, amount + unit select, ✕) without horizontal scroll; sticky **Speichern**.
- Back closes the sheet (editor or share dialog) without saving.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_sticky_actions_flush_with_the_bottom`
