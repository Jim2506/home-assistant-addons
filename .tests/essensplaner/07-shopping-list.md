# Shopping list

**Scope:** The Essensplaner's **Einkaufsliste** tab and the dialog „Was brauchst du?“: recipes on the list (from the planner or from a recipe), quantity scaling and merging, units folded for display, pantry staples, check-off with delay and undo, clearing, emptying with undo, items added by hand with automatic categories (decision 0077), frequent items, item editing, sharing the list as text, live sync between several phones and the offline queue („Einkaufen ohne Empfang“, decision 0010). Sources: `meal_planner/app/shopping.py`, `routes/shopping.py`, `categories.py`, `static/js/views/shopping.js`, `views/check.js`, `shopping-store.js`, `units.js`, DOCS.md sections „Einkaufsliste“ and „Einkaufen ohne Empfang“, decisions 0007, 0010, 0027, 0030, 0032, 0048, 0063, 0067, 0076, 0077. The HA to-do mirror is in `08-todo-sync.md`.

**Preconditions / test data**
- Add-on running; phone viewport 390 px. For multi-phone cases two devices (or two browser profiles) on the same add-on.
- Recipes:
  - R1 „Pasta“ (2 servings): 200 g Spaghetti, 1 Bund Basilikum, 100 ml Milch, Salz n.B., 1 Packung Frischkäse (note „light“), 2 EL Olivenöl.
  - R2 „Auflauf“ (4 servings): 0,5 kg Spaghetti, 2 EL Milch, 50 g Butter, Basilikum n.B., „frischkäse“ 1 Packung (note „Bio“), 1 Dose Tomaten.
  - R3 „Kuchen“ (1 serving): 2 EL Butter, 1 TL Butter, 1 l Milch.
- Pantry („Habe ich immer da“): „Salz“, „Olivenöl“.
- A valid `anthropic_api_key` for the automatic categories, and a second run without key where stated.
- A product linked to „Frischkäse“ (brand „Exquisa“, name „Frischkäse light“) for the product cases.
- Browser dev tools to simulate offline (Network → Offline) and to inspect `localStorage` keys `meal_planner.shop` and `meal_planner.queue`.

---

### MP-SHOP-001 — Put a planned recipe on the list via „Was brauchst du?“
**Priority:** P1   **Type:** Functional
**Preconditions:** R1 planned with 4 servings; list empty.
**Steps:**
1. In the planner tap **Einkaufsliste** on R1.
2. Inspect the dialog; untick „Spaghetti“; tap **Auf die Liste**.
3. Open the **Einkaufsliste** tab.
**Expected:**
- Dialog title „Was brauchst du?“, line „Pasta · 4 Portionen. Was du noch da hast, abwählen: das wird nicht eingekauft.“
- Amounts scaled ×2: 400 g Spaghetti, 2 Bund Basilikum, 200 ml Milch, 2 Packung Frischkäse; „Salz“ and „Olivenöl“ start unticked (pantry, fridge icon pressed).
- On the list: Basilikum, Milch, Frischkäse (note „light“) — no Spaghetti, Salz, Olivenöl. Summary „Für 1 Rezept“, row „Pasta“ with the day (e.g. „Mo., 5.1.“) and „3 Zutaten weggelassen“ (Spaghetti plus the two pantry staples; with only one left off: „1 Zutat weggelassen“).
- Notice „Vorrat prüfen: Olivenöl, Salz“.
**Automated:** `meal_planner/tests/test_ui.py::test_untick_ingredients_and_mark_pantry_staples`, `meal_planner/tests/test_api.py::test_excluded_ingredients_stay_off_the_list`, `meal_planner/tests/test_api.py::test_pantry_staples_are_left_off_by_default`

### MP-SHOP-002 — Put a recipe on the list without plan entry
**Priority:** P2   **Type:** Functional
**Preconditions:** R2 opened from Sammlungen; servings changed with **+** to 6 in the recipe view.
**Steps:**
1. Tap **Einkaufsliste** in the recipe, confirm **Auf die Liste**.
2. Repeat once more.
**Expected:**
- List recipe „Auflauf“ with 6 servings and no day; amounts ×1,5.
- A recipe without plan entry can be added twice (two list rows, quantities summed); a plan entry can be added only once (second add answers the first id).
**Automated:** `meal_planner/tests/test_ui.py::test_put_recipe_on_list_from_detail`, `meal_planner/tests/test_api.py::test_add_plan_entry_scales_and_is_idempotent`

### MP-SHOP-003 — Merging same ingredient across recipes
**Priority:** P1   **Type:** Functional
**Preconditions:** R1 (2 servings) and R2 (4 servings) on the list with their own servings.
**Steps:**
1. Look at Spaghetti, Frischkäse, Basilikum.
**Expected:**
- Spaghetti: 200 g + 0,5 kg → converted to g and summed: „700 g“.
- „Frischkäse“ and „frischkäse“ are one row named with the first spelling, notes collected without duplicates: „light, Bio“; quantity „2 Packung“.
- Basilikum: amount plus a „n.B.“ from the other recipe: „1 Bund + n.B.“.
- An ingredient that only has „n.B.“ shows „n.B.“ (no sum).
- Sums are rounded to one decimal (e.g. 1/3 scaling → „66,7 g“); ≥ 1000 g/ml shown as kg/l („1,5 kg“).
**Automated:** `meal_planner/tests/test_shopping_logic.py::test_merges_case_insensitively_and_keeps_first_spelling`, `meal_planner/tests/test_shopping_logic.py::test_converts_kg_and_l_to_base_units_before_summing`, `meal_planner/tests/test_shopping_logic.py::test_to_taste_in_the_same_unit_is_kept_next_to_the_amount`, `meal_planner/tests/test_shopping_logic.py::test_notes_are_collected_without_duplicates`, `meal_planner/tests/test_ui.py::test_to_taste_next_to_an_amount`

### MP-SHOP-004 — Spoons folded into ml or g on one row
**Priority:** P2   **Type:** Functional
**Preconditions:** R1 (100 ml Milch), R2 (2 EL Milch, 50 g Butter) and R3 (2 EL + 1 TL Butter, 1 l Milch) on the list with their own servings.
**Steps:**
1. Look at the Milch and Butter rows; tick the Milch row.
2. Put only an ingredient with a unit pair that can't be folded on the list (e.g. „Ingwer“ 20 g + 1 EL).
**Expected:**
- Milch: one row „1,1 l“ (100 ml + 2 EL×15 ml + 1000 ml = 1130 ml → shown „1,1 l“); without R3 it is „130 ml“ (DOCS example).
- Butter: „85 g“ (50 g + 2 EL × 15 g + 1 TL × 5 g); 50 g + 2 EL alone gives „80 g“ (DOCS example).
- Ingwer (no gram table entry): „20 g + 1 EL“.
- One checkbox ticks all units of the row; the server keeps one item per unit (two check requests).
**Automated:** `meal_planner/tests/test_ui.py::test_same_name_different_units_is_one_row`, `meal_planner/tests/test_products.py::test_grams_per_spoon_table_matches_the_frontend`

### MP-SHOP-005 — Different units stay separate on the server
**Priority:** P3   **Type:** Edge case
**Preconditions:** Same as MP-SHOP-004.
**Steps:**
1. `GET api/shopping`.
**Expected:**
- Items keyed by (name, unit): e.g. Milch ml and Milch EL are separate items (kg/l already converted to g/ml); the folding is display only.
**Automated:** `meal_planner/tests/test_shopping_logic.py::test_different_units_stay_separate`

### MP-SHOP-006 — Check off with delay, „Erledigt“ section and undo toast
**Priority:** P1   **Type:** Functional
**Preconditions:** 5 open items.
**Steps:**
1. Tick „Milch“; observe for 1 s.
2. Tick „Butter“ and untick it again within 0,5 s.
3. Tap **Rückgängig** in the toast of step 1 (within 5 s of it showing).
4. Tick A, then B quickly; try to undo A.
**Expected:**
- The ticked row stays in place for ~600 ms (`checking` state), then moves to **Erledigt**; toast „„Milch“ abgehakt“ with **Rückgängig**.
- Step 2: nothing sent, no toast (taken back in time).
- Undo unticks Milch; it returns to its category.
- Step 4: only one toast exists at a time, B's toast replaces A's; A must be unticked by hand.
- Ticking and leaving the app at once (switch app / lock phone, or another page in the Home Assistant sidebar) still sends the tick: phone B shows it within ~5 s (flushed on `visibilitychange`/`pagehide`, BUG-138). If B then unticks the item, or clears it and adds it again, it stays open when A opens the add-on again (decision 0103).
**Automated:** `meal_planner/tests/test_ui.py::test_a_checked_item_stays_in_place_for_a_moment`, `meal_planner/tests/test_ui.py::test_a_tick_can_be_taken_back_from_the_toast`, `meal_planner/tests/test_ui.py::test_ticks_made_right_before_the_page_is_left_arrive_at_once`, `meal_planner/tests/test_ui.py::test_a_tick_sent_on_leaving_does_not_come_back`, `meal_planner/tests/test_api.py::test_a_tick_sent_again_changes_nothing`

### MP-SHOP-007 — Checked items stay checked unless more is needed
**Priority:** P1   **Type:** Functional
**Preconditions:** R1 on the list; „Milch 100 ml“ ticked.
**Steps:**
1. Add R3 (needs 1 l Milch) to the list.
2. Untick all; tick „Basilikum“; then raise R1's servings, then take R1 off and add it again with fewer servings.
**Expected:**
- After 1 the Milch ml item is open again (new amount > checked amount).
- Items whose amount did not grow keep their tick (also across rebuilds caused by other recipes).
- Lowering an amount keeps the tick.
**Automated:** `meal_planner/tests/test_api.py::test_checked_items_are_unchecked_only_when_more_is_needed`, `meal_planner/tests/test_shopping_logic.py::test_needs_more`, `meal_planner/tests/test_api.py::test_removing_a_recipe_keeps_checks`

### MP-SHOP-008 — Clear checked items („Erledigt“ trash) and undo
**Priority:** P1   **Type:** Functional
**Preconditions:** 2 recipe items and 1 hand-added item ticked.
**Steps:**
1. Tap the trash button next to **Erledigt** („Erledigte entfernen“).
2. Tap **Rückgängig**.
3. Repeat 1, let the toast expire; then add a recipe that needs more of a cleared item.
**Expected:**
- Toast „3 Artikel entfernt“ (1: „1 Artikel entfernt“) with **Rückgängig**; the **Erledigt** section disappears.
- Undo brings all three back as ticked items. A hand-added one that was still under **Noch nicht einsortiert** is sorted in later as if it had never been removed (BUG-168).
- Hand-added cleared items are deleted; recipe items are hidden and reappear only if a recipe later needs more.
**Automated:** `meal_planner/tests/test_api.py::test_clear_checked_hides_derived_and_deletes_manual`, `meal_planner/tests/test_api.py::test_clearing_checked_items_can_be_undone`, `meal_planner/tests/test_api.py::test_a_waiting_item_still_waits_after_the_undo`, `meal_planner/tests/test_ui.py::test_removals_from_the_list_can_be_undone`

### MP-SHOP-009 — „Liste leeren“ and undo
**Priority:** P1   **Type:** Functional
**Preconditions:** 2 recipes and 3 hand-added items (one ticked) on the list.
**Steps:**
1. Tap **Liste leeren** at the bottom.
2. Tap **Rückgängig**.
3. Repeat 1; meanwhile on another phone delete one of the plan entries; then undo.
**Expected:**
- No confirmation; everything gone, empty text „Die Liste ist leer. Rezepte kommen im Planer über den Einkaufswagen dazu.“; toast „Einkaufsliste geleert“.
- Undo restores recipes (with servings and left-off ingredients), hand items (those under **Noch nicht einsortiert** are still sorted in, BUG-168) and checked states; planner chips show „Auf der Liste“ again.
- A recipe whose plan entry or recipe is gone meanwhile is skipped silently; the rest comes back.
**Automated:** `meal_planner/tests/test_api.py::test_clear_all`, `meal_planner/tests/test_api.py::test_emptying_the_list_can_be_undone`, `meal_planner/tests/test_api.py::test_restore_skips_what_is_gone`, `meal_planner/tests/test_api.py::test_a_waiting_item_still_waits_after_the_undo`

### MP-SHOP-010 — Recipes on the list: servings stepper, remove, undo
**Priority:** P1   **Type:** Functional
**Preconditions:** R1 planned with 2 servings and on the list.
**Steps:**
1. Open „Für 1 Rezept“; tap **+** („Mehr Portionen“) 3 times quickly.
2. Tap **−** down to 1.
3. Tap ✕ („Von der Liste nehmen“), then **Rückgängig**.
**Expected:**
- Each tap updates the number at once; requests run in order; final value 5, amounts ×2,5; the planner entry keeps 2 servings.
- At 1 the **−** button is disabled; at 100 the **+** button is disabled.
- ✕ removes the recipe; toast „Von der Liste genommen“; undo restores it with servings and choices; checked states of its items come back.
- The open/closed state of the „Für N Rezepte“ section persists across redraws.
**Automated:** `meal_planner/tests/test_api.py::test_list_servings_can_be_changed`, `meal_planner/tests/test_api.py::test_list_servings_validation`, `meal_planner/tests/test_ui.py::test_change_servings_on_list_and_see_notes`

### MP-SHOP-011 — Change left-off ingredients afterwards („Zutaten auswählen“)
**Priority:** P2   **Type:** Functional
**Preconditions:** R1 on the list with nothing unticked except pantry.
**Steps:**
1. Tap the recipe name in „Für 1 Rezept“.
2. Untick „Milch“, tap **Speichern**.
3. Reopen, tick „Salz“ again, **Speichern**.
**Expected:**
- Same „Was brauchst du?“ dialog, button label **Speichern**, current choices preset, amounts scaled to the list servings.
- Milch disappears; the row says „N Zutaten weggelassen“.
- Ticking a pantry staple puts it on the list for this recipe; the „Vorrat prüfen“ notice no longer lists it.
- An ingredient listed twice in the recipe is ticked/unticked together.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_untick_ingredients_and_mark_pantry_staples`

### MP-SHOP-012 — Pantry staple toggle in the dialog
**Priority:** P2   **Type:** Functional
**Preconditions:** Dialog „Was brauchst du?“ open for R2.
**Steps:**
1. Tap the fridge button („Butter: habe ich immer da“).
2. Close, open the dialog for another recipe with Butter.
3. Toggle it off again.
**Expected:**
- Button becomes pressed and the Butter checkbox unticks at once (stored on the server immediately, even if the dialog is cancelled).
- In other recipes Butter starts unticked; the list shows „Vorrat prüfen: …, Butter“ when a listed recipe uses it.
- Toggling off ticks the row again; future dialogs tick Butter.
**Automated:** `meal_planner/tests/test_ui.py::test_untick_ingredients_and_mark_pantry_staples`

### MP-SHOP-013 — Add items by hand and keyboard flow
**Priority:** P1   **Type:** Functional
**Preconditions:** List open.
**Steps:**
1. Type „Klopapier“ in „Artikel hinzufügen …“ and press Enter; type „Milch“ and tap **+**.
2. Submit an empty or whitespace-only field.
3. API: `POST api/shopping` with `{"name":"   "}` and with 201 characters.
**Expected:**
- Item appears at once; the field is emptied and keeps focus, so the keyboard stays open for the next item.
- „Milch“ (already a recipe item) and a hand item with the same name show as one row; the recipe item's category leads.
- Empty input: nothing happens.
- API: whitespace → 400 „Name fehlt“; 201 characters → 422.
**Automated:** `meal_planner/tests/test_ui.py::test_the_keyboard_stays_open_for_the_next_item`, `meal_planner/tests/test_api.py::test_manual_items_survive_rebuilds`, `meal_planner/tests/test_security.py::test_long_shopping_items_are_refused`

### MP-SHOP-014 — Automatic category for items added by hand
**Priority:** P2   **Type:** Functional
**Preconditions:** API key set. „Paprika“ exists in a recipe (Obst & Gemüse). „Spülmittel“ and „Zahnpasta“ never seen.
**Steps:**
1. Add „Paprika“, „Spülmittel“, „Zahnpasta“ within one minute.
2. Wait 2 minutes without adding anything (server checks every 30 s).
3. Add „Spülmittel“ again another day.
**Expected:**
- „Paprika“ goes straight to „Obst & Gemüse“.
- The new ones appear under **Noch nicht einsortiert** with „Kommt in ein paar Minuten in die passende Kategorie.“
- After ~2–2,5 min of quiet they are sorted in with one Claude call (visible under KI-Nutzung); an item never waits more than ~10 min even if items keep coming.
- The learned category is reused next time without a call.
- Without API key: new items go straight to „Sonstiges“, nothing waits.
- If the call fails or the daily limit is reached, they become „Sonstiges“.
**Automated:** `meal_planner/tests/test_categories.py::test_items_by_hand_take_a_known_category_and_the_others_wait`, `meal_planner/tests/test_categories.py::test_no_item_waits_longer_than_ten_minutes`, `meal_planner/tests/test_categories.py::test_without_a_key_nothing_waits`, `meal_planner/tests/test_ui.py::test_shopping_items_are_sorted_in_later_and_can_be_changed`

### MP-SHOP-015 — Edit an item: quantity, unit, category
**Priority:** P2   **Type:** Functional
**Preconditions:** „Milch“ row combining recipe items (ml and EL); hand item „Brot“ without amount.
**Steps:**
1. Tap the quantity of „Milch“. Read the dialog; amount and unit share the row equally. Enter „1,5“, unit „l“, category „Getränke“ → **Speichern**.
2. Tap the pencil of „Brot“, enter „2“, unit „Stk.“ → **Speichern**.
3. Enter „abc“ → **Speichern**.
4. Add a recipe that needs more Milch.
**Expected:**
- Milch dialog shows „Jetzt: 1,1 l. Eine neue Menge ersetzt alles.“ and „Die Kategorie gilt auch in den Rezepten.“
- After save: one hand item „Milch 1,5 l“ in „Getränke“; recipe items hidden. The category „Getränke“ is now used for Milch in all recipes and future lists.
- Brot shows „2 Stk.“
- „Die Menge ist keine Zahl.“ for non-numbers; dialog stays open.
- Step 4: the recipe Milch item reappears next to the hand item because the recipes now ask for more.
- Offline: tapping a quantity shows toast „Dafür ist eine Verbindung zu Home Assistant nötig.“
**Automated:** `meal_planner/tests/test_categories.py::test_edit_an_item_category_everywhere_and_its_quantity`, `meal_planner/tests/test_ui.py::test_shopping_items_are_sorted_in_later_and_can_be_changed`, `meal_planner/tests/test_ui.py::test_the_amount_of_a_shopping_item_can_be_read`

### MP-SHOP-016 — Edit the quantity of an item that is still waiting for its category
**Priority:** P3   **Type:** Regression
**Preconditions:** API key set. Add „Grillanzünder“ (unknown name); it sits under **Noch nicht einsortiert**.
**Steps:**
1. Before it is sorted in, tap its pencil, enter „1“ „Packung“, leave category as shown („Sonstiges“) → **Speichern**.
2. Wait 3 minutes.
3. Add „Kerzen“, edit it before it is sorted in and choose a category yourself; wait 3 minutes.
**Expected:**
- After 1: the item shows „1 Packung“ and still sits under **Noch nicht einsortiert**.
- After 2: it is sorted into its category like an item that wasn't edited, with its quantity.
- After 3: „Kerzen“ keeps the category you chose.
**Automated:** `meal_planner/tests/test_categories.py::test_a_waiting_item_still_waits_after_its_quantity_changed`

### MP-SHOP-017 — Frequent items („Häufig“ chips)
**Priority:** P3   **Type:** Functional
**Preconditions:** Hand items added and cleared: „Klopapier“ 3×, „Batterien“ 2×, „Kerzen“ 1×; 9 other names 2× each.
**Steps:**
1. Open the list (none of them on it).
2. Tap the „Klopapier“ chip.
**Expected:**
- Chips (with history icon) for names added at least twice, most often first, at most 8; „Kerzen“ missing.
- Tapping adds it (`aria-label` „Klopapier hinzufügen“) and the chip disappears while it is on the list (also for an offline add).
**Automated:** `meal_planner/tests/test_api.py::test_frequent_manual_items`, `meal_planner/tests/test_ui.py::test_frequent_items_and_store_order`

### MP-SHOP-018 — Store order of categories
**Priority:** P2   **Type:** Functional
**Preconditions:** Items in all categories.
**Steps:**
1. View the open items.
**Expected:**
- Headings in this order: Obst & Gemüse, Brot & Backwaren, Nudeln, Reis & Getreide, Konserven & Vorräte, Gewürze, Öle & Soßen, Getränke, Fleisch & Fisch, Milch, Käse & Eier, Tiefkühl, Sonstiges; within a category alphabetical (case-insensitive).
- **Noch nicht einsortiert** comes before all categories; **Erledigt** last.
**Automated:** `meal_planner/tests/test_api.py::test_items_sorted_unchecked_first_then_store_order`, `meal_planner/tests/test_ui.py::test_frequent_items_and_store_order`

### MP-SHOP-019 — Linked product and variant under the item
**Priority:** P3   **Type:** Functional
**Preconditions:** „Frischkäse“ linked to „Exquisa Frischkäse light“; R1 on the list.
**Steps:**
1. View the Frischkäse row; share the list.
**Expected:**
- Under the item: note „light“ and the product line with icon „Exquisa Frischkäse light“.
- In the shared text: „• Frischkäse (light) – 1 Packung · Exquisa Frischkäse light“.
**Automated:** `meal_planner/tests/test_products.py::test_the_shopping_list_shows_the_linked_product`, `meal_planner/tests/test_api.py::test_shopping_items_carry_ingredient_notes`

### MP-SHOP-020 — Share the list („Liste teilen“)
**Priority:** P2   **Type:** Functional
**Preconditions:** Open and checked items; once on a phone (Web Share available), once on a desktop browser without `navigator.share`, once with clipboard blocked.
**Steps:**
1. Tap the share icon („Liste teilen“) next to the heading.
2. Cancel the share sheet.
**Expected:**
- Text starts with „Einkaufsliste“, then a blank line, the category name and „• Name (Sorte) – Menge · Produkt“ lines; only open items; checked ones are left out.
- Phone: share sheet opens; cancelling does nothing (no toast).
- Without share: toast „Liste kopiert: in eine Nachricht einfügen.“; clipboard blocked: „Teilen geht in diesem Browser nicht.“
- The share icon is hidden when no open items exist.
**Automated:** `meal_planner/tests/test_ui.py::test_the_shopping_list_is_shared_as_text`

### MP-SHOP-021 — Recipe edits and deletions follow on the list
**Priority:** P1   **Type:** Integration
**Preconditions:** R1 on the list, „Milch“ ticked.
**Steps:**
1. Edit R1: change Milch 100 ml → 50 ml, add „Parmesan 30 g“, **Speichern**.
2. Delete recipe R2 while it is on the list.
3. Merge ingredient names „Spaghetti“ and „Nudeln“ under **Zutaten und Vorrat**.
**Expected:**
- List rebuilds automatically: Milch 50 ml (stays ticked: less needed), Parmesan new.
- Deleting a recipe removes it from planner and list.
- Merged names show as one row; left-off choices and pantry follow the new name.
**Automated:** `meal_planner/tests/test_api.py::test_update_recipe_rebuilds_shopping_list`, `meal_planner/tests/test_api.py::test_merge_updates_shopping_list`

### MP-SHOP-022 — Several phones see each other's changes
**Priority:** P1   **Type:** Integration
**Preconditions:** Phones A and B on the **Einkaufsliste** tab.
**Steps:**
1. A ticks „Milch“; B waits.
2. B adds „Eier“; A waits.
3. A adds an item (the cursor stays in the add field), then starts typing the next one while B ticks something. A's list is scrolled down.
4. A opens the edit dialog while B clears checked.
**Expected:**
- Each change appears on the other phone within ~5 s (polling every 5 s, also on return to the app and on `online`).
- Step 3: B's tick shows on A within ~5 s too (BUG-193). The text, the cursor and the open keyboard stay, also in the middle of a word, and the rows on the screen don't jump.
- No redraw while a dialog is open, while a tick is waiting, or while another tab is shown; the update comes afterwards.
- Both tick the same item: no error, result checked.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_the_list_follows_other_phones_after_an_item_was_added`, `meal_planner/tests/test_ui.py::test_typing_goes_on_while_the_list_follows_another_phone`, `meal_planner/tests/test_ui.py::test_a_tick_waiting_for_its_moment_survives_the_list_of_another_phone`, `meal_planner/tests/test_ui.py::test_the_rows_stay_under_the_finger_when_the_list_follows`

### MP-SHOP-023 — Offline: tick, add, clear and undo, then reconnect
**Priority:** P1   **Type:** Functional
**Preconditions:** List opened once online on phone A; then airplane mode (or dev tools Offline).
**Steps:**
1. Tick 2 items, add „Brot“, clear checked, tap **Rückgängig**.
2. Close the app (kill the Companion app), go online, reopen.
**Expected:**
- Status line „Offline. Die Liste zeigt den letzten Stand; Änderungen werden auf dem Handy gespeichert. (4 Änderungen warten)“.
- Changes are visible at once; „Brot“ has a clock icon (title „noch nicht übertragen“) and sits under **Noch nicht einsortiert**.
- Queue survives closing the app (`localStorage` `meal_planner.queue`); after reconnect: „4 Änderungen werden übertragen …“, then the status line disappears and phone B sees the result.
- Order is kept: ticks, add, clear, restore are replayed in sequence, each applied once: „Brot“ is there once, also with two tabs open over plain HTTP or when the app was closed before the answer (BUG-135, decision 0103).
**Automated:** `meal_planner/tests/test_ui.py::test_offline_changes_are_queued_and_synced`, `meal_planner/tests/test_ui.py::test_js_shopping_queue_applies_to_the_cached_list`, `meal_planner/tests/test_ui.py::test_two_tabs_over_http_add_a_waiting_item_once`, `meal_planner/tests/test_ui.py::test_an_item_whose_answer_the_page_never_saw_is_added_once`

### MP-SHOP-024 — Offline: actions that need the server
**Priority:** P2   **Type:** Negative
**Preconditions:** Offline as in MP-SHOP-023.
**Steps:**
1. Tap ✕ on a list recipe, **Liste leeren**, a servings **+**, a recipe name („Zutaten auswählen“) and an item quantity.
**Expected:**
- Each shows toast „Dafür ist eine Verbindung zu Home Assistant nötig.“ and changes nothing; the status line switches to „Offline …“.
- After the toast the servings stepper shows the saved count again (not the tapped one), its buttons enabled as before (BUG-038).
**Automated:** `meal_planner/tests/test_ui.py::test_list_servings_changed_offline_show_the_saved_count_again` (the servings stepper; the other actions manual)

### MP-SHOP-025 — Offline conflict: item cleared on another phone
**Priority:** P2   **Type:** Edge case
**Preconditions:** Phone A offline with „Milch“ ticked on its cached list; phone B online.
**Steps:**
1. B unticks nothing but clears checked („Erledigte entfernen“) including Milch.
2. A (still offline) unticks Milch, then goes online.
**Expected (per code):**
- A's queued untick is replayed by name/unit; the server row is hidden (cleared), so Milch does not reappear on either phone; no error toast („updated: 0“ is not an error).
- A hand-added item that B cleared is deleted; A's queued tick for it changes nothing.
**Automated:** partial: `meal_planner/tests/test_api.py::test_check_by_key_for_manual_item_and_missing_item`

### MP-SHOP-026 — Offline queue: server refuses or fails
**Priority:** P2   **Type:** Negative
**Preconditions:** Dev tools to make `POST api/shopping` answer 422 (e.g. request blocking/override) and `POST api/shopping/check` answer 500.
**Steps:**
1. Add an item that gets 422; tick an item that gets 500 six times in a row.
**Expected:**
- Refused (400/403/404/409/410/413/422): dropped at once, toast „Nicht gespeichert („<Name>“): <Fehlermeldung>“ (8 s).
- Server error (500): the op stays and is retried with the next flushes; after 5 failed tries it is dropped with the same toast. Later ops wait behind it.
**Automated:** `meal_planner/tests/test_ui.py::test_a_check_off_answered_with_a_server_error_is_kept_and_sent_again`

### MP-SHOP-027 — Check-off addressed by name and unit
**Priority:** P2   **Type:** Edge case
**Preconditions:** Items „Äpfel“ (Stk.), „Weißwein“ (ml); a rebuild changes item ids.
**Steps:**
1. Tick „Äpfel“ while another phone changes recipe servings (rebuild).
2. API: `POST api/shopping/check` with `{"name":"äpfel","unit":"Stk.","checked":true}`; with `unit: "g"`; with `name: "Weisswein"`.
**Expected:**
- The tick survives the rebuild (addressed by name+unit, not id).
- Name compared casefolded (Ä/ä, ß/ss equal), unit exact: `unit: "g"` updates 0 items (no error).
**Automated:** `meal_planner/tests/test_api.py::test_check_by_key_is_case_insensitive_and_unit_exact`, `meal_planner/tests/test_api.py::test_check_by_key_survives_a_rebuild`, `meal_planner/tests/test_shopping_logic.py::test_one_key_for_names_with_sharp_s_and_in_the_excluded_list`

### MP-SHOP-028 — First open without connection and without cache
**Priority:** P3   **Type:** Edge case
**Preconditions:** Fresh browser profile; open the app online on another tab first, then go offline before opening **Einkaufsliste**.
**Steps:**
1. Switch to **Einkaufsliste**.
**Expected:**
- The tab waits up to 8 s for data (1,5 s when a cache exists), then shows the empty list with „Offline …“ status; no crash. Adding items still works and is queued.
**Automated:** none (manual only)

### MP-SHOP-029 — Very long list
**Priority:** P3   **Type:** Edge case
**Preconditions:** 15 recipes and 40 hand items on the list (≈ 150 rows).
**Steps:**
1. Scroll, tick quickly 20 items in a row, clear checked, undo.
**Expected:**
- Rows don't jump under the thumb during fast ticking (600 ms delay per row; later ticks keep earlier waiting rows ticked).
- Clear/undo handles all items (restore accepts up to 2000 items).
- Polling does not visibly lag the phone.
**Automated:** none (manual only)

### MP-SHOP-030 — Back gesture, accessibility and 390 px layout
**Priority:** P2   **Type:** UX
**Preconditions:** Phone, 390 px.
**Steps:**
1. Open „Was brauchst du?“, then back gesture; open the item edit dialog, back gesture.
2. Check long names with notes and products, the stepper, chips and the bottom add bar with the keyboard open.
**Expected:**
- Back closes the sheet only; the list stays.
- Each row is a `<label>` with a checkbox; the quantity button has `aria-label` „<Name> ändern“; icon buttons have labels („Mehr Portionen“, „Weniger Portionen“, „Von der Liste nehmen“, „Erledigte entfernen“, „Hinzufügen“).
- Tapping the quantity button does not tick the row.
- No horizontal scrolling; the add bar stays above the keyboard; colors follow the HA theme.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`
