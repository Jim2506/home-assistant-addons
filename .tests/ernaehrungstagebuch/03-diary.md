# Ernährungstagebuch: Diary

**Scope:** The **Tagebuch** tab (`views/diary.js`, `diary.py`, `routes/diary.py`): a day with its three meals (Frühstück, Mittag, Abend), sums per meal and day, the delta card; editing an entry (amount, unit, time, meal), deleting with undo; edit mode („Auswählen“) to move/copy/delete several entries; copying a day or a meal from another day; idempotent saves, conflicts (`base`), day navigation. Entering new food is in 04-adding-food.md; offline behaviour only where it touches these flows.

**Preconditions / test data**
- Person Anna, goals kcal 2000 / Fett 70 / KH 250 / Eiweiß 100, slot times 11:00 / 15:00.
- Products: „Haferflocken“ 370 kcal/100 g, F 7, KH 59, E 13.5, portion „Esslöffel“ 10 g; „Apfel“ (general food, piece weight).
- Today: Frühstück: Haferflocken 50 g (185 kcal) at 07:30 and Apfel 1 Stück; Mittag: quick entry „Kantine“ 650 kcal at 12:15. Yesterday: Frühstück with 2 entries, Abend with 1 entry.
- Toasts with **Rückgängig** stay a few seconds; undo must be tapped before they disappear.

### NT-DIA-001 — Day view with meals and sums
**Priority:** P1   **Type:** Functional
**Preconditions:** Test data above.
**Steps:**
1. Open **Tagebuch** (today).
**Expected:**
- Sections „Frühstück“, „Mittag“, „Abend“ in that order; entries within a meal sorted by time.
- Each meal header shows „<kcal> kcal · F <g> · KH <g> · E <g>“ (rounded to whole numbers), empty meals show no sum line.
- Entry rows show name, „50 g · 07:30“, „1 Stück (<g> g) · …“, „Schnelleintrag · 12:15“ and kcal rounded.
- Card on top: total kcal = sum of all entries; „noch X kcal“ = 2000 − total, rounded.
**Automated:** `nutrition_tracker/tests/test_api.py::test_diary_sums_per_slot_and_day`

### NT-DIA-002 — Navigate between days and back to today
**Priority:** P2   **Type:** Functional
**Preconditions:** Test data.
**Steps:**
1. Tap the left arrow (previous day), then the right arrow.
2. Tap a day in the week strip; tap the day in the middle (calendar) and pick a date 3 weeks ago; tap **Zu heute**.
**Expected:**
- Each step shows the selected day's entries; the week strip shows Monday–Sunday of that day's week.
- **Zu heute** returns to today.
- A day not in the phone's copy and unreachable offline shows „Dieser Tag ist nicht auf dem Handy gespeichert. Was schon eingetragen ist, erscheint, sobald Home Assistant erreichbar ist.“
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview`, `test_offline_delete_with_undo_and_unknown_day`

### NT-DIA-003 — Edit the amount and unit of an entry
**Priority:** P1   **Type:** Functional
**Preconditions:** Haferflocken 50 g today.
**Steps:**
1. Tap the entry; change **Menge** to 3 and **Einheit** to „Esslöffel (10 g)“; watch the values; tap **Speichern**.
**Expected:**
- Values update while typing: 30 g → „111 kcal“, „Fett 2,1 · KH 17,7 · Eiweiß 4,1 g“.
- Toast „Gespeichert“ (no undo); row shows „3 × Esslöffel (30 g)“ and 111 kcal; day sums updated.
- Server stores grams 30.0, kcal 111.0 (amount × unit grams, nutrients = per100 × grams / 100, rounded to 0.1).
**Automated:** `nutrition_tracker/tests/test_api.py::test_units_portion_piece_and_package`

### NT-DIA-004 — Entry keeps its values when the product changes
**Priority:** P1   **Type:** Regression
**Preconditions:** Haferflocken 50 g (185 kcal) today.
**Steps:**
1. On the products page change Haferflocken to 400 kcal/100 g.
2. Reopen today's diary; then edit the entry's amount to 100 g.
**Expected:**
- After step 1 the entry still shows 185 kcal.
- After step 2 it shows 370 kcal (scaled from the entry's own copy, not the changed product); a new entry of Haferflocken uses 400.
**Automated:** `nutrition_tracker/tests/test_api.py::test_changing_the_product_does_not_rewrite_the_diary`

### NT-DIA-005 — Change time and meal of an entry
**Priority:** P2   **Type:** Functional
**Preconditions:** Haferflocken at 07:30 in Frühstück.
**Steps:**
1. Tap the entry; set Uhrzeit 12:00 → the Mahlzeit select jumps to Mittag; set Mahlzeit back to Frühstück manually; **Speichern**.
**Expected:**
- Entry at 12:00 stays in Frühstück (manual choice wins); sorted by time within Frühstück.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_changing_the_time_picks_the_slot`

### NT-DIA-006 — Invalid amount or missing time in the edit form
**Priority:** P2   **Type:** Negative
**Preconditions:** Any product entry.
**Steps:**
1. Set Menge to „0“ and tap **Speichern**; set Menge „-3“; set Menge „abc“.
2. Set a valid Menge, clear Uhrzeit, **Speichern**.
**Expected:**
- Values area shows „Bitte eine Menge eingeben.“ and saving shows „Bitte eine Menge eingeben.“; nothing sent.
- Step 2: „Bitte eine Uhrzeit angeben.“
**Automated:** none (manual only)

### NT-DIA-007 — Huge amount is refused by the server
**Priority:** P3   **Type:** Negative
**Preconditions:** Any product entry; online.
**Steps:**
1. Set Menge to 100001 (g); **Speichern**.
**Expected:**
- The form closes optimistically, then a toast „Nicht gespeichert: Ungültige Eingabe: Menge“ appears; after refresh the entry has its old amount.
- 100000 is accepted.
**Automated:** none (manual only)

### NT-DIA-008 — Delete an entry with undo
**Priority:** P1   **Type:** Functional
**Preconditions:** Haferflocken entry.
**Steps:**
1. Tap the entry → **Löschen**.
2. Tap **Rückgängig** in the toast „Eintrag gelöscht“.
**Expected:**
- No confirmation question; the entry disappears and sums drop.
- After undo it is back with the same id, values, time and meal; server row `deleted=0`.
- Without undo: `deleted=1`, not shown on the day, not in week sums.
**Automated:** `nutrition_tracker/tests/test_api.py::test_delete_and_restore`, `nutrition_tracker/tests/test_ui.py::test_quick_entry_edit_and_delete_with_undo`

### NT-DIA-009 — Edit a quick entry
**Priority:** P2   **Type:** Functional
**Preconditions:** „Kantine“ 650 kcal.
**Steps:**
1. Tap it: the quick form opens with „Was?“, kcal, Fett, Kohlenhydrate, Eiweiß.
2. Change kcal to 700, add Eiweiß 30; **Speichern**.
**Expected:**
- Toast „Gespeichert“; row shows 700 kcal, still „Schnelleintrag“; protein sum +30.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_quick_entry_edit_and_delete_with_undo`

### NT-DIA-010 — Edit mode: select single entries and a whole meal
**Priority:** P2   **Type:** Functional
**Preconditions:** Test data (today has entries).
**Steps:**
1. Tap the check icon „Auswählen“ at the top.
2. Tick one entry; then tick the circle in front of „Frühstück“.
3. Untick the Frühstück circle.
**Expected:**
- Edit mode: rows become checkboxes, the slot **+** buttons and the floating **+** are hidden; a bar shows „Antippen“, then „1 Eintrag“ / „N Einträge“ on one line (`test_select_bar_names_the_count_on_one_line`), with Verschieben, Kopieren, Löschen and **Fertig**.
- Action icons are disabled while 0 are selected.
- Meal circle selects/deselects all entries of that meal; it is checked only when all are selected.
- On a day without entries the „Auswählen“ icon is not shown.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_edit_mode_moves_and_deletes_several`

### NT-DIA-011 — Move entries to another day and meal, with undo
**Priority:** P1   **Type:** Functional
**Preconditions:** Today Frühstück 2 entries, Mittag 1.
**Steps:**
1. **Auswählen** → select all 3 → Verschieben.
2. Dialog „3 Einträge verschieben“: Tag = tomorrow, Mahlzeit = Abend → **Verschieben**.
3. Tap **Rückgängig** on „3 verschoben“.
**Expected:**
- Default Tag is the current day, Mahlzeit „wie bisher“.
- After step 2 today is empty; tomorrow's Abend has 3 entries with unchanged times and values.
- Undo puts each entry back to its own original day and meal (Frühstück ×2, Mittag ×1).
**Automated:** `nutrition_tracker/tests/test_api.py::test_bulk_move_to_another_day_and_slot`, `nutrition_tracker/tests/test_ui.py::test_edit_mode_moves_and_deletes_several`

### NT-DIA-012 — Move keeping the day, changing only the meal
**Priority:** P2   **Type:** Functional
**Preconditions:** Mittag entry today.
**Steps:**
1. Select it → Verschieben → Tag unchanged, Mahlzeit Frühstück → **Verschieben**.
**Expected:**
- Entry now in Frühstück of the same day; time unchanged.
**Automated:** `nutrition_tracker/tests/test_api.py::test_bulk_move_to_another_day_and_slot`

### NT-DIA-013 — Move with an empty date
**Priority:** P3   **Type:** Negative
**Preconditions:** One entry selected.
**Steps:**
1. Verschieben → clear the Tag field → **Verschieben**.
2. Close; tap „Von einem anderen Tag kopieren“ and clear „Von“.
3. `POST api/entries/bulk` with `{"action": "move", "ids": ["<id>"]}` (neither day nor slot).
**Expected:**
- Step 1: „Bitte einen Tag wählen.“ in the dialog, which stays open; no request.
- Step 2: the choice of meals is gone and **Kopieren** is disabled.
- Step 3: 400 „Bitte einen Tag oder eine Mahlzeit wählen.“
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_bulk_move_without_a_day_says_so`, `nutrition_tracker/tests/test_ui.py::test_copy_from_a_cleared_day_disables_copying` (step 3: none)

### NT-DIA-014 — Copy selected entries to another day, with undo
**Priority:** P1   **Type:** Functional
**Preconditions:** Today Frühstück 2 entries.
**Steps:**
1. Select both → Kopieren. Dialog „2 Einträge kopieren“: default Tag is tomorrow; keep Mahlzeit „wie bisher“ → **Kopieren**.
2. Check tomorrow; then tap **Rückgängig** on „2 kopiert nach …“.
**Expected:**
- Tomorrow's Frühstück has 2 new entries (new ids) with the same values and times; originals unchanged.
- Undo deletes only the copies.
**Automated:** `nutrition_tracker/tests/test_api.py::test_bulk_copy_makes_new_entries_once`

### NT-DIA-015 — Copy is sent once even if repeated
**Priority:** P2   **Type:** Regression
**Preconditions:** API client.
**Steps:**
1. `POST api/entries/bulk` `{action:"copy", ids:[A], new_ids:[N], day:<d>}` twice.
2. Send with `new_ids` of different length, or duplicate new ids; send copy without `day`.
**Expected:**
- Second call adds nothing, `changed` 1 both times.
- Step 2: 400 „Für jede Kopie wird eine neue ID gebraucht.“ / 400 „Bitte einen Tag wählen.“
**Automated:** `nutrition_tracker/tests/test_api.py::test_bulk_copy_makes_new_entries_once`

### NT-DIA-016 — Bulk delete with undo
**Priority:** P1   **Type:** Functional
**Preconditions:** 3 entries today.
**Steps:**
1. **Auswählen** → select 3 → Löschen.
2. Tap **Rückgängig** on „3 gelöscht“.
**Expected:**
- All 3 disappear, sums 0; edit mode ends. Undo restores all 3 with their meals and values.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_edit_mode_moves_and_deletes_several`

### NT-DIA-017 — Copy a meal from yesterday
**Priority:** P1   **Type:** Functional
**Preconditions:** Yesterday Frühstück 2 entries, Abend 1.
**Steps:**
1. Today: tap the copy icon „Von einem anderen Tag kopieren“.
2. „Von“ defaults to yesterday; under „Was?“ choose „Frühstück“ (shows its entry names) → **Kopieren**.
3. Tap **Rückgängig** on „Frühstück kopiert“.
**Expected:**
- Hint „Nach <heute>, in dieselbe Mahlzeit.“; „Ganzer Tag“ shows „3 Einträge, <kcal> kcal“; only meals with entries are offered.
- Today's Frühstück gets the 2 entries (same times, same values); undo removes them.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_copy_a_slot_from_yesterday`

### NT-DIA-018 — Copy a whole day; source day empty
**Priority:** P2   **Type:** Functional
**Preconditions:** Yesterday 3 entries; a day 5 days ago with no entries.
**Steps:**
1. Copy dialog → keep „Ganzer Tag“ → **Kopieren**.
2. Open the dialog again, pick the empty day.
**Expected:**
- Step 1: toast „Tag kopiert“; all 3 entries in their meals today.
- Step 2: „An diesem Tag ist nichts eingetragen.“; **Kopieren** disabled.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_copy_a_slot_from_yesterday`

### NT-DIA-019 — Copying a day into itself is not possible
**Priority:** P3   **Type:** Edge case
**Preconditions:** Today has 3 entries.
**Steps:**
1. Copy dialog → set „Von“ to today.
2. Set „Von“ to yesterday.
**Expected:**
- Step 1: „Das ist der Tag, in den kopiert wird.“; **Kopieren** is disabled.
- Step 2: yesterday's meals are offered again.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_copy_from_the_shown_day_is_refused`

### NT-DIA-020 — Copied „Gegessen?“ meal is not linked to the plan
**Priority:** P2   **Type:** Integration
**Preconditions:** Essensplaner installed; yesterday's Abend recorded via „Gegessen?“.
**Steps:**
1. Copy yesterday's Abend to today.
2. In the Essensplaner tap „Gegessen?“ again for yesterday's plan entry.
**Expected:**
- The copy has no plan link (`plan_id` null); un-marking in the Essensplaner removes only the original, not the copy.
**Automated:** `nutrition_tracker/tests/test_planner.py::test_a_recorded_meal_copied_in_the_diary_is_not_recorded_twice`

### NT-DIA-021 — Same entry saved twice / conflicting change from another device
**Priority:** P1   **Type:** Regression
**Preconditions:** Same entry open on phone A and phone B.
**Steps:**
1. On A change the amount to 80 g, **Speichern**.
2. On B (still showing 50 g, without refreshing) change to 60 g, **Speichern**.
**Expected:**
- B's change is refused: toast „Nicht gespeichert: Der Eintrag wurde inzwischen auf einem anderen Gerät geändert.“ and the newer state (80 g) is shown.
- If A deleted it instead: „… auf einem anderen Gerät gelöscht.“
- Resending the identical body (lost answer) changes nothing and is not an error.
**Automated:** `nutrition_tracker/tests/test_integrity.py::test_a_change_from_an_older_state_is_refused`, `test_an_entry_deleted_elsewhere_doesnt_come_back_from_an_old_change`, `nutrition_tracker/tests/test_api.py::test_sending_an_entry_twice_changes_nothing`

### NT-DIA-022 — Diary left open over midnight
**Priority:** P2   **Type:** Edge case
**Preconditions:** Tagebuch open on today at 23:58.
**Steps:**
1. Leave the app open until 00:02; then tap the floating **+** and add an entry.
**Expected:**
- The diary moves on to the new day; the new entry goes to the new day in Frühstück with time ~00:02.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_diary_left_open_overnight_moves_on_to_the_new_day`

### NT-DIA-023 — Phone time zone differs from the HA server
**Priority:** P3   **Type:** Edge case
**Preconditions:** HA host in UTC, phone in Europe/Berlin (UTC+1); time 00:30 local.
**Steps:**
1. Add an entry at 00:30 local time.
**Expected:**
- Day and time come from the phone (local date, „00:30“, Frühstück); the entry appears on the phone's today. Note for sensors: the server's „heute“ may differ for this hour (check with the HA sensors tester).
**Automated:** none (manual only)

### NT-DIA-024 — Back gesture closes the entry sheet and the bulk dialog
**Priority:** P2   **Type:** UX
**Preconditions:** Phone (Android back gesture or browser back).
**Steps:**
1. Open an entry; use back.
2. Enter edit mode, open Verschieben; use back.
**Expected:**
- Back closes the sheet/dialog without saving and stays on **Tagebuch** (does not leave the app or change tab).
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_the_back_gesture_closes_the_add_dialog_and_subpages`

### NT-DIA-025 — Phone layout (390 px)
**Priority:** P3   **Type:** UX
**Preconditions:** 390 × 844 viewport; a day with 15 entries.
**Steps:**
1. Scroll the day; open edit mode; open an entry.
**Expected:**
- Long product names wrap/ellipsize without horizontal scroll; the floating **+** stays in place while scrolling, with room for it below the last entry; select bar stays at the bottom; entry sheet buttons sticky and flush with the bottom.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_the_add_button_stays_while_scrolling`, `test_sticky_actions_flush_with_the_bottom`

### NT-DIA-026 — Entries range for the phone copy limited to 92 days
**Priority:** P3   **Type:** Negative
**Preconditions:** API client.
**Steps:**
1. `GET api/entries?from=2026-01-01&to=2026-04-02` (92 days) and `…&to=2026-04-03`; `from` after `to`.
**Expected:**
- 92-day span (from..to with difference 91) answers the list; difference ≥ 92 or reversed → 400 „Bitte höchstens 92 Tage auf einmal.“
**Automated:** `nutrition_tracker/tests/test_api.py::test_entries_between_two_days_for_the_phone`

### NT-DIA-027 — Swipe left on an entry to delete it (feature 0003)
**Priority:** P1   **Type:** UX
**Preconditions:** Today's test data; the Companion app on Android with gesture navigation, and on iOS (iPhone); a second run in the phone's browser.
**Steps:**
1. Put a finger on the Haferflocken row (not at the screen edge) and drag it slowly to the left, about a quarter of the row; let go.
2. Drag it left past about half of the row; let go.
3. Tap **Rückgängig** in the snackbar.
4. Scroll the day up and down with a finger that starts on an entry row, also slightly diagonally.
5. Start a left swipe on a row close to the screen's left and right edge.
6. Switch on „Bewegung reduzieren“ in the phone's settings and repeat step 1.
**Expected:**
- 1: the row follows the finger, behind it the red layer with the delete icon and „Löschen“ in the HA theme's error colour (also in the dark theme); it slides back on release; nothing opens.
- 2: the row is gone at once, the meal and day sums drop by 185 kcal, the snackbar says „Eintrag gelöscht“ with „Rückgängig“; no question, no sheet.
- 3: the entry is back with 50 g, 07:30, Frühstück.
- 4: the page scrolls as before; no row moves sideways or is deleted.
- 5: the system back gesture does not fight the swipe: a swipe started on the row deletes or slides back, a swipe from the very edge is the system's back (the app's back handling, NT-DIA-024).
- 6: the row still follows the finger, but returns or disappears without an animation.
- It feels right: no accidental deletes while scrolling a full day of entries for a minute.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_a_full_left_swipe_deletes_the_entry_at_once`, `test_a_swipe_delete_can_be_undone`, `test_short_right_and_vertical_drags_delete_and_open_nothing`, `test_the_row_follows_the_finger_over_the_delete_layer_and_slides_back` (synthesized touch events; real scrolling, edge gestures and reduced motion manual only)
