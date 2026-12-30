# Ernährungstagebuch: Profile and goals

**Scope:** **Profil** page (`views/profile.js`), `PUT/GET api/profile` (`routes/profile.py`, `profiles.py`, `models.ProfileIn` / `GoalsIn`): day goals for kcal, Fett, Kohlenhydrate, Eiweiß; the week goal text; body data (Größe, Start-, Zielgewicht); meal slot times („Mittag ab“, „Abend ab“) and how they assign entries to Frühstück/Mittag/Abend (`slot_at`, `format.js slotAt`). Sensors, backup and usage are other areas and only touched where they sit on this page.

**Preconditions / test data**
- Person Anna, no profile saved yet (fresh DB or new HA user).
- Number input in German format („1,5“, „1.500“) and English („1.5“) are both accepted by `decimal()`.
- Server limits (models.py): kcal goal ≤ 20000, protein/carbs/fat ≤ 2000, none negative; a goal of 0 is stored as no goal; height 50–260 cm; start/target weight 20–400 kg; times `HH:MM` 00:00–23:59.
- Validation errors from the server appear as „Ungültige Eingabe: <Feld>“ under the form (e.g. „Ungültige Eingabe: Ziele kcal“).

### NT-GOAL-001 — Defaults of a new profile
**Priority:** P2   **Type:** Functional
**Preconditions:** Anna never saved a profile.
**Steps:**
1. Open **Profil**.
**Expected:**
- All goal and body fields empty; „Mittag ab“ 11:00, „Abend ab“ 15:00.
- Below the goals: „Das Wochenziel ist 7 × das Tagesziel.“
- `GET api/profile` returns goals all `null`, `noon_from` "11:00", `evening_from` "15:00".
**Automated:** `nutrition_tracker/tests/test_api.py::test_profile_defaults`

### NT-GOAL-002 — Save goals and see them in the diary
**Priority:** P1   **Type:** Functional
**Preconditions:** Today has entries totalling 1500 kcal, 50 g Fett, 180 g KH, 60 g Eiweiß.
**Steps:**
1. Enter kcal 2000, Fett 70, Kohlenhydrate 250, Eiweiß 100; tap **Speichern**.
2. Open **Tagebuch** today.
**Expected:**
- Toast „Profil gespeichert“; week text becomes „Wochenziel: 14000 kcal (7 × Tagesziel)“.
- Diary card: „1.500 kcal gegessen von 2.000“, right side „noch 500 kcal“; progress bar at 75 %.
- Macros: Fett „50/70 g“ „noch 20 g“, Kohlenhydrate „180/250 g“ „noch 70 g“, Eiweiß „60/100 g“ „noch 40 g“.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_goals_in_the_profile_show_in_the_diary`

### NT-GOAL-003 — Goal exceeded is shown as over
**Priority:** P2   **Type:** Functional
**Preconditions:** kcal goal 2000, Fett goal 70; today 2150 kcal, 80 g Fett.
**Steps:**
1. Open **Tagebuch**; open **Übersicht**.
**Expected:**
- „150 kcal zu viel“ in the over (red) style; bar full (capped at 100 %) and marked over.
- Fett „10 g zu viel“.
- Day ring in the week strip shown red.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview`

### NT-GOAL-004 — Only some goals set
**Priority:** P2   **Type:** Edge case
**Preconditions:** none
**Steps:**
1. Set only kcal 1800, leave macros empty; **Speichern**.
2. Open **Tagebuch**.
**Expected:**
- Macros show „kein Ziel“ and no „/goal“ part; kcal line uses 1800.
**Automated:** none (manual only)

### NT-GOAL-005 — kcal goal 0 saves as no goal
**Priority:** P2   **Type:** Edge case
**Preconditions:** kcal goal 2000 saved.
**Steps:**
1. Enter kcal „0“; **Speichern**.
2. Open **Tagebuch**; then reload and open **Profil**.
**Expected:**
- Step 1: toast „Profil gespeichert“, no error under the form; the week text becomes „Das Wochenziel ist 7 × das Tagesziel.“
- Step 2: the diary shows „Ziel festlegen“; the kcal field in **Profil** is empty.
- Clearing the field instead does the same.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_kcal_goal_of_0_saves_as_no_goal`, `nutrition_tracker/tests/test_api.py::test_a_goal_of_0_is_no_goal`

### NT-GOAL-006 — Macro goal 0 saves as no goal
**Priority:** P3   **Type:** Edge case
**Preconditions:** none
**Steps:**
1. Enter Fett „0“; **Speichern**; open **Tagebuch** with 10 g fat eaten.
**Expected:**
- Saved as no goal, as for kcal: the diary shows „kein Ziel“ for Fett, and after a reload the field in **Profil** is empty.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_a_kcal_goal_of_0_saves_as_no_goal`, `nutrition_tracker/tests/test_api.py::test_a_goal_of_0_is_no_goal` (saving)

### NT-GOAL-007 — Non-numeric and negative input
**Priority:** P2   **Type:** Negative
**Preconditions:** none
**Steps:**
1. Enter kcal „abc“; **Speichern**.
2. Enter kcal „2000“, Eiweiß „-5“; **Speichern**.
**Expected:**
- Step 1: „Ziele, Größe und Gewichte müssen Zahlen sein.“ (client side, no request).
- Step 2: server refuses: „Ungültige Eingabe: Ziele Eiweiß“.
**Automated:** none (manual only)

### NT-GOAL-008 — Upper limits
**Priority:** P3   **Type:** Edge case
**Preconditions:** none
**Steps:**
1. Save kcal 20000 → then 20001.
2. Save Kohlenhydrate 2000 → then 2001.
**Expected:**
- 20000 and 2000 are saved; 20001 → „Ungültige Eingabe: Ziele kcal“, 2001 → „Ungültige Eingabe: Ziele Kohlenhydrate“.
**Automated:** none (manual only)

### NT-GOAL-009 — German number formats
**Priority:** P3   **Type:** Edge case
**Preconditions:** none
**Steps:**
1. Enter kcal „1.800“, Fett „65,5“, Größe „178,5“; **Speichern**; reload.
**Expected:**
- Saved as 1800, 65.5, 178.5; displayed back as „1800“, „65,5“, „178,5“; week text „Wochenziel: 12600 kcal (7 × Tagesziel)“.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_js_amounts_slots_and_search`

### NT-GOAL-010 — Body data limits
**Priority:** P2   **Type:** Negative
**Preconditions:** none
**Steps:**
1. Größe 49 → **Speichern**; Größe 261.
2. Startgewicht 19; Zielgewicht 401.
3. Größe 180, Startgewicht 90, Zielgewicht 80 → **Speichern**.
**Expected:**
- 1–2: „Ungültige Eingabe: Größe“ / „… Startgewicht“ / „… Zielgewicht“.
- 3: saved; **Bericht** shows BMI with height 180 cm (e.g. 90 kg → BMI 27,8).
**Automated:** none (manual only)

### NT-GOAL-011 — Evening must start after noon
**Priority:** P2   **Type:** Negative
**Preconditions:** none
**Steps:**
1. Set „Mittag ab“ 15:00 and „Abend ab“ 15:00; **Speichern**.
2. Set „Mittag ab“ 16:00, „Abend ab“ 12:00; **Speichern**.
**Expected:**
- Both: „Abend muss später beginnen als Mittag.“; profile unchanged.
**Automated:** `nutrition_tracker/tests/test_api.py::test_profile_rejects_slots_in_wrong_order_and_bad_times`

### NT-GOAL-012 — Slot times assign entries to meals (boundaries)
**Priority:** P1   **Type:** Functional
**Preconditions:** „Mittag ab“ 11:00, „Abend ab“ 15:00.
**Steps:**
1. Add product entries via the floating **+** (by time) and set Uhrzeit to 00:00, 10:59, 11:00, 14:59, 15:00, 23:59 (watch the „Mahlzeit“ select after changing the time).
**Expected:**
- 00:00 and 10:59 → Frühstück; 11:00 and 14:59 → Mittag; 15:00 and 23:59 → Abend (boundary time belongs to the later slot).
- The Mahlzeit can still be changed manually after the time.
**Automated:** `nutrition_tracker/tests/test_api.py::test_slot_follows_the_time_and_the_persons_slot_times`, `nutrition_tracker/tests/test_ui.py::test_changing_the_time_picks_the_slot`

### NT-GOAL-013 — Changed slot times move the entries that followed them (feature 0005)
**Priority:** P1   **Type:** Functional
**Preconditions:** „Mittag ab“ 11:00, „Abend ab“ 15:00. Entries: 11:30 in Mittag (entered by time), 15:00 in Abend (entered by time) on today and on a day four weeks ago, 10:30 in Mittag (added with Mittag's **+** in the morning).
**Steps:**
1. Change „Mittag ab“ to 12:00 and „Abend ab“ to 17:00; **Speichern**.
2. Open the diary today and the day four weeks ago.
**Expected:**
- Hint under „Mahlzeiten“: „Änderst du die Zeiten, wandern deine Einträge mit, außer denen, die du selbst einer anderen Mahlzeit zugeordnet hast.“
- Snackbar „Profil gespeichert · 3 Einträge neu zugeordnet“ with „Rückgängig“.
- 11:30 is in Frühstück; both 15:00 entries are in Mittag; 10:30 stays in Mittag (chosen by hand). The meal sums follow.
- New entries at 11:30 go to Frühstück.
**Automated:** `nutrition_tracker/tests/test_api.py::test_changing_the_slot_times_moves_entries_of_every_day_and_in_both_directions`, `…::test_an_entry_whose_meal_was_chosen_apart_from_its_time_keeps_it`, `nutrition_tracker/tests/test_ui.py::test_new_slot_times_move_the_entries_and_the_diary_shows_them_at_once`

### NT-GOAL-014 — Extreme slot times
**Priority:** P3   **Type:** Edge case
**Preconditions:** none
**Steps:**
1. Set „Mittag ab“ 00:00, „Abend ab“ 00:01; **Speichern**; add an entry at 08:00 via the floating **+**.
**Expected:**
- Saved; the entry goes to Abend; Frühstück can only be chosen manually.
**Automated:** none (manual only)

### NT-GOAL-015 — Saving offline keeps the input
**Priority:** P2   **Type:** Negative
**Preconditions:** App open, then connection to HA lost.
**Steps:**
1. Change kcal goal; **Speichern**.
**Expected:**
- „Ohne Verbindung lässt sich das Profil nicht speichern. Die Eingaben bleiben stehen: bitte später noch einmal „Speichern“.“; fields keep the typed values; the button is enabled again.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_saving_the_profile_offline_says_it_needs_a_connection`

### NT-GOAL-016 — Week goal is 7 × day goal in the overview
**Priority:** P2   **Type:** Functional
**Preconditions:** kcal goal 2000; entries on 3 days this week.
**Steps:**
1. Open **Übersicht** → **Deine Woche**.
**Expected:**
- Week goal 7 × 2000 = 14000 kcal; remaining = 14000 − week sum; average per day uses only the 3 days with entries.
**Automated:** partial: `nutrition_tracker/tests/test_recipes.py::test_week_sums_per_day_from_monday`

### NT-GOAL-017 — Profile on a phone (390 px)
**Priority:** P3   **Type:** UX
**Preconditions:** Phone or DevTools 390 × 844.
**Steps:**
1. Open **Profil**; scroll through; focus each field.
**Expected:**
- Goals in a two-column grid, no horizontal scroll; numeric keyboard (`inputmode="decimal"`) for numbers, time picker for „Mittag ab“/„Abend ab“; **Speichern** fully visible.
**Automated:** none (manual only)

### NT-GOAL-018 — Profile without API key
**Priority:** P3   **Type:** UX
**Preconditions:** `anthropic_api_key` empty.
**Steps:**
1. Open **Profil**.
**Expected:**
- The row „KI-Nutzung und Kosten“ is there as with a key, so past calls and costs stay visible.
- Note at the bottom „Ohne Anthropic-API-Key in der Add-on-Konfiguration lassen sich Packungsfotos nicht auslesen und allgemeine Lebensmittel nicht schätzen. Scannen und Open Food Facts gehen auch so.“
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_usage_page_from_profil` (the row)

### NT-GOAL-019 — Undo of moved entries (feature 0005)
**Priority:** P2   **Type:** Functional
**Preconditions:** As NT-GOAL-013 step 1, snackbar still shown.
**Steps:**
1. Tap **Rückgängig** in the snackbar.
2. Open the diary; then **Profil** → **Speichern** again without changes.
**Expected:**
- The moved entries are back in their old meals; „Mittag ab“ / „Abend ab“ stay 12:00 / 17:00.
- The second save shows „Profil gespeichert“ only; nothing moves.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_undo_puts_the_moved_entries_back_and_keeps_the_new_times`

### NT-GOAL-020 — Entries waiting on this phone are re-slotted too (feature 0005)
**Priority:** P2   **Type:** Offline
**Preconditions:** Real phone in the Companion app; „Abend ab“ 15:00.
**Steps:**
1. Flight mode on; enter something at 15:00 (Abend); the status says „1 Änderung warten“.
2. Flight mode off; before the status clears, open **Profil**, set „Abend ab“ 17:00, **Speichern**.
**Expected:**
- Snackbar „Profil gespeichert · 1 Eintrag neu zugeordnet“; the entry is in Mittag on this phone and on the server (another device after reload).
**Automated:** `nutrition_tracker/tests/test_ui.py::test_an_entry_waiting_on_this_phone_is_sent_before_the_slot_times_are_saved`

### NT-GOAL-021 — Another phone of the same person (feature 0005)
**Priority:** P3   **Type:** Offline
**Preconditions:** Anna on phone A and phone B, both with today's 15:00 entry in Abend; „Abend ab“ 15:00.
**Steps:**
1. Phone B offline: change the amount of the 15:00 entry (waits).
2. Phone A online: „Abend ab“ 17:00, **Speichern** (the entry moves to Mittag).
3. Phone B online again; reload the day on both phones.
**Expected:**
- Phone B's amount change is accepted (no „Nicht gespeichert: Der Eintrag wurde inzwischen auf einem anderen Gerät geändert.“), because moving doesn't change the entry's state stamp.
- The entry keeps the meal phone B sent with its change (Abend): a change still waiting on another phone keeps the meal it was made with.
- A day phone B didn't open again shows the old meal there until it is loaded (offline only).
**Automated:** partial: `nutrition_tracker/tests/test_api.py::test_a_reslotted_entry_keeps_its_updated_stamp`
