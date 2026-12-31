# Body values and Bericht (Ernährungstagebuch)

**Scope:** Gewicht, Hüfte and Taille per person and day (`routes/body.py`: `PUT/DELETE api/measurements/{kind}/{day}`, `GET api/report?kind=&days=`) and the **Bericht** tab (`app/static/js/views/report.js`): latest value card, BMI and progress, "Heute" quick entry with −/+, period chips, line chart, list with edit/delete/undo, values for other days. The profile fields used here (Größe, Startgewicht, Zielgewicht) are entered in **Profil**. There is no export or print function for the Bericht (backup is covered elsewhere). Offline entry of measurements is in 09-offline.md.

**Preconditions / test data:**
- Add-on running; person "Anna" (HA user), second person "Ben". 390 px viewport, locale de-DE.
- Profile of Anna: Größe 180 cm, Startgewicht 90 kg, Zielgewicht 80 kg (unless a case says otherwise).
- Seed values via API where convenient: `PUT api/measurements/weight/<YYYY-MM-DD>` with `{"value": 86}`.
- Display: one decimal with comma ("86,0 kg"); changes signed with "+", "−" or "±"; dates in the list like "Mo., 14.12.26".
- Ranges enforced by the server: weight 20–400 kg, hip and waist 30–300 cm; no future days.

---

### NT-BODY-001 — Enter today's weight with the quick entry
**Priority:** P1   **Type:** Functional
**Preconditions:** A weight of 86 kg 7 days ago; nothing today.
**Steps:**
1. Open **Bericht** (kind **Gewicht** is preselected).
2. Check the field next to "Heute", tap **Weniger** twice, tap **Eintragen**.
**Expected:**
- The field starts with the latest value "86,0"; after two taps it shows "85,8" (step 0,1 kg).
- After **Eintragen**: card shows "85,8 kg" with "Heute"; first list row shows "−0,2 kg"; the chart has 2 points.
- Toast "Gewicht gespeichert" with **Rückgängig**; the button label is now **Ändern** (today has a value).
**Automated:** `nutrition_tracker/tests/test_ui.py::test_weight_report_quick_entry_and_undo`

### NT-BODY-002 — Undo of the quick entry
**Priority:** P2   **Type:** Functional
**Preconditions:** As NT-BODY-001 directly after **Eintragen**.
**Steps:**
1. Tap **Rückgängig** in the toast.
**Expected:**
- Today's value is deleted again (there was none before); the list has 1 row; card back to "86,0 kg".
- If today already had a value before (e.g. 86,5), undo puts 86,5 back instead of deleting.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_weight_report_quick_entry_and_undo` (first variant)

### NT-BODY-003 — A second value on the same day replaces the first
**Priority:** P1   **Type:** Functional
**Preconditions:** Today 85,8 kg entered.
**Steps:**
1. Type "85,4" into the "Heute" field and tap **Ändern**.
2. Call `GET api/report?kind=weight`.
**Expected:**
- One row for today with 85,4 kg; no duplicate row.
- The API has a single value for today; sending the same `PUT` again changes nothing (idempotent).
**Automated:** `nutrition_tracker/tests/test_body.py::test_one_value_per_day_and_kind`

### NT-BODY-004 — Stepper for hip and waist, and with an empty field
**Priority:** P3   **Type:** Edge case
**Preconditions:** No values for Hüfte; no weight at all for a fresh person.
**Steps:**
1. **Bericht** → **Hüfte**: tap **Mehr** once with the empty field.
2. **Gewicht** for a person without weight and without Startgewicht: tap **Mehr** once.
**Expected:**
- Hüfte steps by 0,5 cm; from empty it starts at 90 → "90,5".
- Gewicht from empty starts at 70 → "70,1"; with a Startgewicht in the profile the field already shows the start weight.
- Placeholder of the empty field is the unit ("kg" / "cm").
**Automated:** none (manual only)

### NT-BODY-005 — Invalid input in the quick entry
**Priority:** P2   **Type:** Negative
**Preconditions:** Bericht open.
**Steps:**
1. Clear the field and tap **Eintragen**.
2. Type "abc" and tap **Eintragen**.
3. Type "0" and tap **Eintragen**.
**Expected:**
- In each case the red line under the field says "Bitte einen Wert eingeben."; nothing is sent, no toast.
- Comma and point decimals ("85,5", "85.5") are both accepted.
**Automated:** none (manual only)

### NT-BODY-006 — Out-of-range values are refused in the form
**Priority:** P2   **Type:** Negative
**Preconditions:** Online.
**Steps:**
1. Gewicht: enter "15" next to "Heute" → **Eintragen**.
2. Gewicht: enter "401" → **Eintragen**.
3. Taille: tap **+** ("Taille für einen anderen Tag"), enter "25" → **Speichern**.
4. Send `PUT api/measurements/weight/<today>` with `{"value": 900}`.
**Expected:**
- Steps 1 and 2: "Gewicht muss zwischen 20 und 400 kg liegen." under the field, no toast; the typed value stays.
- Step 3: "Taille muss zwischen 30 und 300 cm liegen." in the dialog, which stays open; Hüfte the same with "Hüfte".
- Nothing is sent or stored (`GET api/report` unchanged).
- Step 4: 400 with the same text.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_value_out_of_range_is_refused_before_sending`, `nutrition_tracker/tests/test_body.py::test_values_are_checked` (API), `nutrition_tracker/tests/test_frontend.py::test_body_ranges_on_the_phone_match_the_server`

### NT-BODY-007 — Future days are refused
**Priority:** P2   **Type:** Negative
**Preconditions:** Online.
**Steps:**
1. Tap **+** ("Gewicht für einen anderen Tag").
2. Try to choose tomorrow in "Tag" (the picker has max = today); if the browser lets you type it, save.
3. Send `PUT api/measurements/weight/<tomorrow>` with `{"value": 80}`.
**Expected:**
- The picker does not offer future dates.
- If forced: toast "Nicht gespeichert: Messungen in der Zukunft gehen nicht."
- API: 400 with detail "Messungen in der Zukunft gehen nicht."
**Automated:** partial: `nutrition_tracker/tests/test_body.py::test_values_are_checked`

### NT-BODY-008 — Value for another day via +
**Priority:** P1   **Type:** Functional
**Preconditions:** **Taille** selected, no values.
**Steps:**
1. Tap **+** ("Taille für einen anderen Tag").
2. "Tag" = 2 days ago, "Taille (cm)" = "91,5" → **Speichern**.
**Expected:**
- Dialog title "Taille", buttons **Abbrechen** and **Speichern** (no **Löschen** for a new value).
- List shows the date with "91,5 cm"; toast "Taille gespeichert" with **Rückgängig**.
- With an empty day or value: "Bitte Tag und Wert angeben." in the dialog.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_waist_on_another_day_edit_and_delete`

### NT-BODY-009 — Edit a value and delete it with undo
**Priority:** P1   **Type:** Functional
**Preconditions:** Taille 91,5 cm two days ago.
**Steps:**
1. Tap the row; change to "90" → **Speichern**.
2. Tap the row again → **Löschen**.
3. Tap **Rückgängig**.
**Expected:**
- After 1: row shows "90,0 cm".
- After 2: row gone, toast "Taille gelöscht" with **Rückgängig**.
- After 3: "90,0 cm" back.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_waist_on_another_day_edit_and_delete`

### NT-BODY-010 — Move a value to another day, undo restores both days
**Priority:** P2   **Type:** Functional
**Preconditions:** Weight 86 kg on day A (5 days ago); no value on day B (3 days ago).
**Steps:**
1. Tap the row of day A, change "Tag" to day B, keep the value → **Speichern**.
2. Tap **Rückgängig**.
**Expected:**
- After 1: day A has no value, day B has 86,0 kg.
- After 2: day A has 86,0 kg again, day B has none.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_undo_of_a_move_puts_the_value_back`, `nutrition_tracker/tests/test_body.py::test_move_to_another_day_is_one_change`

### NT-BODY-011 — Moving onto a day that already has a value
**Priority:** P2   **Type:** Edge case
**Preconditions:** Weight 86 on day A (5 days ago), 85 on day B (3 days ago) and 84 on day C (60 days ago); the period "1 Monat" is shown.
**Steps:**
1. Edit day A, set "Tag" to day B → **Speichern** (no warning is shown).
2. Tap **Rückgängig**.
3. Edit day A, set "Tag" to day C → **Speichern**.
4. Tap **Rückgängig**; then choose "3 Monate".
5. Go offline and repeat steps 3 and 4; go online again.
**Expected:**
- Step 1 replaces the value of day B with 86 (one value per day) and removes day A.
- Step 2 restores A = 86 and B = 85.
- Step 3: day A's row is gone; day C isn't shown in this period.
- Step 4 restores A = 86 and C = 84, although day C lies before the shown period.
- Step 5: the undo says "Wird rückgängig gemacht, sobald Home Assistant erreichbar ist."; once online, A = 86 and C = 84.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_undo_of_a_move_onto_a_day_with_a_value_puts_both_back`, `nutrition_tracker/tests/test_ui.py::test_undo_of_a_move_onto_a_day_outside_the_period_puts_its_value_back`, `nutrition_tracker/tests/test_ui.py::test_undo_of_a_move_made_offline_waits_for_the_answer`

### NT-BODY-012 — Moving with a refused value must not lose the original
**Priority:** P1   **Type:** Negative
**Preconditions:** Weight 86 kg on day A (5 days ago).
**Steps:**
1. Tap the row of day A, change "Tag" to day B (3 days ago) and the value to "500" → **Speichern**.
2. Tap **Abbrechen** and reload the Bericht.
3. Send `PUT api/measurements/weight/<day B>` with `{"value": 500, "from_day": "<day A>"}`; reload the Bericht.
**Expected:**
- Step 1: "Gewicht muss zwischen 20 und 400 kg liegen." in the dialog, which stays open; nothing is sent.
- Step 3: 400 with the same text. A move is one request, so a refused one changes neither day.
- After steps 2 and 3 day A still has 86 kg and day B none.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_value_out_of_range_is_refused_before_sending`, `nutrition_tracker/tests/test_ui.py::test_a_refused_move_keeps_the_old_day`, `nutrition_tracker/tests/test_body.py::test_a_refused_move_keeps_the_old_day`

### NT-REP-001 — Weight card with progress and BMI
**Priority:** P1   **Type:** Functional
**Preconditions:** Profile 180 cm / start 90 / target 80; weights 86 (7 days ago).
**Steps:**
1. Open **Bericht**.
**Expected:**
- "86,0 kg" with the day label; "−4,0 kg seit Start (90,0 kg)".
- Progress bar 40 % with "Start 90,0 kg" and "Ziel 80,0 kg"; "noch 6,0 kg bis zum Ziel" and "40 %".
- "BMI 26,5" with "Übergewicht".
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_weight_report_quick_entry_and_undo`, `nutrition_tracker/tests/test_body.py::test_report_with_change_bmi_and_progress`

### NT-REP-002 — Target reached and overshoot clamp
**Priority:** P2   **Type:** Edge case
**Preconditions:** Start 90, target 80.
**Steps:**
1. Enter today's weight 80,0.
2. Change it to 78,0.
3. Change it to 92,0.
**Expected:**
- 80,0: "Ziel erreicht", 100 %.
- 78,0: "Ziel erreicht", progress stays 100 % (clamped), "−12,0 kg seit Start".
- 92,0: "noch 12,0 kg bis zum Ziel", 0 % (clamped), "+2,0 kg seit Start".
**Automated:** partial: `nutrition_tracker/tests/test_body.py::test_progress_is_clamped`

### NT-REP-003 — Gaining weight as the goal
**Priority:** P2   **Type:** Functional
**Preconditions:** Profile start 60, target 65. Weight today 62.
**Steps:**
1. Open **Bericht**.
**Expected:**
- "+2,0 kg seit Start (60,0 kg)"; progress 40 % ((60 − 62) / (60 − 65)); "noch 3,0 kg bis zum Ziel".
- At 65 or above: "Ziel erreicht".
**Automated:** none (manual only)

### NT-REP-004 — No start weight in the profile: first weight is the start
**Priority:** P2   **Type:** Functional
**Preconditions:** Profile without Startgewicht and Zielgewicht; weights 70 (20 days ago), 71,5 (today).
**Steps:**
1. Open **Bericht**.
**Expected:**
- "+1,5 kg seit Start (70,0 kg)".
- No progress bar; hint "Mit Start- und Zielgewicht im Profil steht hier der Fortschritt." with link **Profil**.
- API: `start` 70, `target`/`progress` null.
**Automated:** `nutrition_tracker/tests/test_body.py::test_start_is_the_first_weight_without_profile`

### NT-REP-005 — Start weight equal to target weight
**Priority:** P3   **Type:** Edge case
**Preconditions:** Profile start 80, target 80; weight 80,5.
**Steps:**
1. Open **Bericht**.
**Expected:**
- No progress (API `progress` null, no division by zero); the hint "Mit Start- und Zielgewicht im Profil steht hier der Fortschritt." appears although both are set (record as UX finding).
**Automated:** none (manual only)

### NT-REP-006 — BMI without height and BMI classes
**Priority:** P2   **Type:** Functional
**Preconditions:** Profile without Größe, then with 180 cm.
**Steps:**
1. Without Größe: open **Bericht**.
2. With 180 cm: enter today 59,0 / 59,9 / 81,0 / 97,2 in turn.
**Expected:**
- Without height: "Mit der Größe im Profil steht hier auch der BMI."; list rows without "BMI".
- 59,0 → "BMI 18,2 Untergewicht"; 59,9 → "BMI 18,5 Normalgewicht" (18,49 is rounded to 18,5 before classifying); 81,0 → "25,0 Übergewicht"; 97,2 → "30,0 Adipositas".
- Each list row shows its own BMI ("BMI 26,5").
**Automated:** partial: `nutrition_tracker/tests/test_body.py::test_report_with_change_bmi_and_progress`

### NT-REP-007 — Hip and waist card
**Priority:** P2   **Type:** Functional
**Preconditions:** Hüfte 100 (40 days ago), 98,5 (today).
**Steps:**
1. **Bericht** → **Hüfte**, period **1 Monat**.
**Expected:**
- "98,5 cm" with "Heute"; "−1,5 cm seit <date of the first value, e.g. Do., 12.11.26>" (first value overall, even outside the period).
- No BMI, no progress, no target line in the chart.
- With a single value: no "seit" line. Without any: "Noch nichts eingetragen."
**Automated:** partial: `nutrition_tracker/tests/test_body.py::test_hip_and_waist_have_no_bmi_or_target`

### NT-REP-008 — Period chips and the period boundary
**Priority:** P2   **Type:** Functional
**Preconditions:** Weights exactly 30, 31, 89, 91 and 200 days ago and today.
**Steps:**
1. Tap **1 Monat**, **3 Monate**, **6 Monate**, **1 Jahr** in turn.
**Expected:**
- 1 Monat (30 days): values from today − 30 days inclusive: the 30-days-ago value is listed, the 31-days-ago one not.
- 3 Monate (90): 89 listed, 91 not. 6 Monate (180): 91 listed, 200 not. 1 Jahr (365): all.
- The card (latest value) is the same in every period.
- The chart's x-axis runs from the start date of the period (left label) to "Heute" (right label).
**Automated:** partial: `nutrition_tracker/tests/test_body.py::test_report_with_change_bmi_and_progress`

### NT-REP-009 — Change of the first value in the period counts the value before it
**Priority:** P2   **Type:** Functional
**Preconditions:** Weights 89 (40 days ago), 86,5 (20 days ago).
**Steps:**
1. Period **1 Monat**.
**Expected:**
- The row of 20 days ago shows "−2,5 kg" (compared with the 89 outside the period), not empty.
- The very first value ever shows no change.
**Automated:** `nutrition_tracker/tests/test_body.py::test_report_with_change_bmi_and_progress`

### NT-REP-010 — Empty period
**Priority:** P2   **Type:** Edge case
**Preconditions:** Only one weight, 60 days ago.
**Steps:**
1. Period **1 Monat**.
**Expected:**
- Card still shows that latest weight (with its date label).
- Chart area: "In diesem Zeitraum ist nichts eingetragen."; list: "Keine Einträge in diesem Zeitraum."
- The "Heute" field starts with the latest value.
**Automated:** none (manual only)

### NT-REP-011 — Chart details
**Priority:** P3   **Type:** UX
**Preconditions:** Weights over the last month between 84 and 86, target 80.
**Steps:**
1. Look at the chart in **1 Monat**.
2. Repeat with a single value in the period.
**Expected:**
- Three horizontal grid lines with labels; dashed target line labelled "Ziel" (weight only); the y range includes the target.
- One dot per value, connected by a line, placed by date (gaps between days visible).
- Screen readers get "Verlauf 86,0 bis 84,0 kg".
- A single value renders one dot without errors (y padding at least 0,5).
**Automated:** none (manual only)

### NT-REP-012 — List order and change colors
**Priority:** P3   **Type:** UX
**Preconditions:** Weights going up and down over a month.
**Steps:**
1. Read the list under "Einträge".
**Expected:**
- Newest first; each row with date, BMI (weight), value and the change to the previous value.
- Increases have the `up` style; an unchanged value shows "±0,0 kg".
**Automated:** none (manual only)

### NT-REP-013 — Report API parameters
**Priority:** P3   **Type:** Negative
**Preconditions:** Anna's session.
**Steps:**
1. `GET api/report?kind=weight&days=6`, `days=3661`, `kind=bauch`.
2. `GET api/report` without parameters.
**Expected:**
- 1: 422 with a German validation message (not FastAPI English).
- 2: weight over 30 days (`days` 30, `since` = today − 30).
**Automated:** none (manual only)

### NT-REP-014 — Measurements are private per person
**Priority:** P1   **Type:** Security
**Preconditions:** Anna has weights; Ben has none.
**Steps:**
1. Open **Bericht** as Ben.
2. As Ben, `DELETE api/measurements/weight/<a day Anna has>`.
**Expected:**
- Ben sees "Noch kein Gewicht eingetragen."
- Ben's delete changes nothing for Anna (it only addresses Ben's own values).
**Automated:** `nutrition_tracker/tests/test_body.py::test_delete_and_privacy`

### NT-REP-015 — Rounding of stored values
**Priority:** P3   **Type:** Edge case
**Preconditions:** Online.
**Steps:**
1. Enter "85,25" for today; then "85,256" via API.
**Expected:**
- Server stores two decimals (85,25 / 85,26); the screen shows one decimal ("85,3" or "85,2" by locale rounding); changes in the list are computed from the stored values.
**Automated:** none (manual only)

### NT-REP-016 — Profile change updates the Bericht
**Priority:** P2   **Type:** Functional
**Preconditions:** Weights entered; profile with 180 cm, start 90, target 80.
**Steps:**
1. **Profil**: change Zielgewicht to 75, Größe to 170 → **Speichern**.
2. Open **Bericht**.
**Expected:**
- Progress, "noch … kg bis zum Ziel", target line and every BMI (card and list) use the new values.
**Automated:** none (manual only)

### NT-REP-017 — Phone layout 390 px
**Priority:** P2   **Type:** UX
**Preconditions:** 390 px viewport, values in every kind.
**Steps:**
1. Go through Gewicht, Hüfte, Taille and all periods; open the edit dialog.
**Expected:**
- Kind tabs and four period chips fit without horizontal scroll; the stepper, field and **Eintragen** sit in one row.
- The dialog's buttons (**Löschen**, **Abbrechen**, **Speichern**) stay reachable with the keyboard open; the back gesture closes the dialog.
**Automated:** none (manual only)
