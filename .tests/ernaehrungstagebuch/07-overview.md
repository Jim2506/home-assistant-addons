# Overview and week (Ernährungstagebuch)

**Scope:** The **Übersicht** tab (`app/static/js/views/overview.js`): "Dein Tag" (kcal gauge, macro bars), "Nährwertverteilung" (kcal split by macro), "Deine Woche" (bar chart, day table, week sums), plus the shared day navigation and week strip (`app/static/js/week.js`) that Übersicht and Tagebuch both show. The view computes everything on the phone from the local copy (`store.js` `dayData`/`weekData`, decision 0041); `GET api/week` (`routes/diary.py`) gives the same sums for the API. Diary entry editing itself is covered elsewhere.

**Preconditions / test data:**
- Add-on running (locally `uvicorn app.main:app --port 8100` or inside HA). Browser at a 390 px wide phone viewport (DevTools device mode) unless a case says otherwise; locale de-DE.
- Person "Anna" (HA user) with a product "Haferflocken" at 370 kcal, 7 g fat, 59 g carbs, 13.5 g protein, 1 g sugar per 100 g.
- Goals in **Profil**: kcal 2000, Fett 70, Kohlenhydrate 250, Eiweiß 100 (unless a case says "no goals").
- Second person "Ben" (another HA user) for privacy checks.
- Number format: integers with German thousands separator (`1.110`), "–" for an unknown value.
- The app opens on **Tagebuch**; switch with the bottom bar button **Übersicht**.

---

### NT-OVW-001 — Today's gauge against the kcal goal
**Priority:** P1   **Type:** Functional
**Preconditions:** Goal kcal 500 (for easy numbers). One entry today: 100 g Haferflocken (370 kcal).
**Steps:**
1. Open **Übersicht**.
**Expected:**
- Under "Dein Tag" the half-circle gauge shows **370** and "von 500 kcal".
- The gauge fill covers 74 % of the arc and is not red.
- Below it: "noch 130 kcal".
**Automated:** `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview`

### NT-OVW-002 — Over the kcal goal turns red
**Priority:** P2   **Type:** Functional
**Preconditions:** Goal kcal 500. Today 200 g Haferflocken (740 kcal).
**Steps:**
1. Open **Übersicht**.
**Expected:**
- Gauge shows 740 / "von 500 kcal", the arc is full (capped at 100 %) and has the `over` (red) style.
- Text "240 kcal zu viel" in red.
- The week strip ring of today is full and red.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview` (checks "240 kcal zu viel" on another day and one `.ring.over`)

### NT-OVW-003 — Exactly at the goal
**Priority:** P3   **Type:** Edge case
**Preconditions:** Goal kcal 370. Today exactly 100 g Haferflocken (370 kcal).
**Steps:**
1. Open **Übersicht**.
**Expected:**
- Gauge full, not red; text "noch 0 kcal".
- Week table row of today: difference "0" (no sign), "100 %", not red.
- Week strip ring of today full, not red and not green: today is never marked as kept (feature 0010). The same entry on a past day is green (`kept`).
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_kept_days_are_green_in_the_strip_and_the_week_chart` (a past day exactly at the goal), `nutrition_tracker/tests/test_ui.py::test_all_marks_agree_on_today_just_over_the_goal`

### NT-OVW-004 — No goals set
**Priority:** P2   **Type:** Edge case
**Preconditions:** Profile without any goals (all goal fields empty). Some entries today and on one other day this week.
**Steps:**
1. Open **Übersicht**.
2. Tap **Ziele festlegen**.
**Expected:**
- Gauge shows the kcal eaten with "kcal" under it, no fill, no "noch … kcal" line.
- Macro rows show only "<n> g" without "/ goal", without percentage and without a bar.
- Hint "Ohne Ziel gibt es nichts zu vergleichen." with the link button **Ziele festlegen**; tapping it opens **Profil**.
- Week strip: days with entries show a full ring in the quiet "nogoal" color, days without entries an empty track.
- Week chart has no dashed goal line; week table shows kcal only (no "/ goal", no Differenz, no %).
- Week sums show only "Gegessen" and "Ø pro Tag" (no "Wochenziel", "Übrig", "Erreicht").
**Automated:** none (manual only)

### NT-OVW-005 — Partial goals (kcal and only some macros)
**Priority:** P2   **Type:** Edge case
**Preconditions:** Goals: kcal 2000, Eiweiß 100; Fett and Kohlenhydrate empty. Entries today.
**Steps:**
1. Open **Übersicht**.
**Expected:**
- Gauge and week use the kcal goal normally.
- "Eiweiß" row: "<n> / 100 g" with "<pct> %" and a bar; over 100 g the bar is red (`over`).
- "Fett" and "Kohlenhydrate" rows: only "<n> g", no bar, no percentage.
- No "Ohne Ziel gibt es nichts zu vergleichen." hint (it depends on the kcal goal only).
**Automated:** none (manual only)

### NT-OVW-006 — Only macro goals, no kcal goal
**Priority:** P3   **Type:** Edge case
**Preconditions:** Goals: Eiweiß 100 only, kcal empty.
**Steps:**
1. Open **Übersicht**.
**Expected:**
- Gauge without goal ("kcal"), hint "Ohne Ziel gibt es nichts zu vergleichen." with **Ziele festlegen** is shown.
- The Eiweiß bar still shows against 100 g.
- Week strip, chart and week table behave as without goal (NT-OVW-004).
**Automated:** none (manual only)

### NT-OVW-007 — Macro bars and percentages
**Priority:** P2   **Type:** Functional
**Preconditions:** Goals Fett 70, Kohlenhydrate 250, Eiweiß 100. Today 200 g Haferflocken (14 g fat, 118 g carbs, 27 g protein).
**Steps:**
1. Open **Übersicht**.
**Expected:**
- "Fett 14 / 70 g 20 %", "Kohlenhydrate 118 / 250 g 47 %", "Eiweiß 27 / 100 g 27 %" (values rounded to whole grams, % rounded).
- Each bar's width matches its percentage; none is red.
- Add entries until Fett > 70 g: the Fett bar is capped at 100 % width and red, the % shows the real value (e.g. "120 %").
**Automated:** none (manual only)

### NT-OVW-008 — Nährwertverteilung (kcal split by macro)
**Priority:** P2   **Type:** Functional
**Preconditions:** Today: 100 g Haferflocken (7 g fat, 59 g carbs, 1 g sugar, 13.5 g protein).
**Steps:**
1. Open **Übersicht** and look at "Nährwertverteilung".
**Expected:**
- A stacked bar with three parts and a table with columns "Gramm", "kcal", "Anteil".
- Rows: Fett 7 g / 63 kcal; Kohlenhydrate 59 g / 236 kcal; "davon Zucker" 1 g (no kcal, no share); Eiweiß 14 g / 54 kcal (13.5 × 4 = 54).
- Shares are computed from the macro kcal (Fett 9, Kohlenhydrate and Eiweiß 4 kcal/g), not from the entry kcal: 63 / 353 = 18 %, 236 / 353 = 67 %, 54 / 353 = 15 %.
- The shares may not add to exactly 100 % due to rounding; no error.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview` (only checks "davon Zucker")

### NT-OVW-009 — Split with kcal-only quick entries
**Priority:** P3   **Type:** Edge case
**Preconditions:** Today only a **Schnelleintrag** "Kuchen", 400 kcal, no Fett/Kohlenhydrate/Eiweiß.
**Steps:**
1. Open **Übersicht**.
**Expected:**
- Gauge shows 400 kcal.
- Nährwertverteilung shows "Noch nichts mit Nährwerten eingetragen." (no table, no stacked bar), although kcal are counted.
- Macro rows show "0 g".
**Automated:** none (manual only)

### NT-OVW-010 — Empty day
**Priority:** P2   **Type:** Edge case
**Preconditions:** Goals set. No entries on the shown day.
**Steps:**
1. Open **Übersicht** on a day without entries.
**Expected:**
- Gauge "0" / "von 2.000 kcal", no fill; "noch 2.000 kcal".
- Macro rows "0 / 70 g 0 %" etc.
- Nährwertverteilung: "Noch nichts mit Nährwerten eingetragen."
- No error, no empty-state crash.
**Automated:** none (manual only)

### NT-OVW-011 — Week chart: bars and goal line
**Priority:** P2   **Type:** Functional
**Preconditions:** Goal kcal 2000, today Wednesday or later in the week. Entries: Monday 1800 kcal, Tuesday 2600 kcal, today 1700 kcal; later days of the week empty.
**Steps:**
1. Open **Übersicht** → "Deine Woche".
**Expected:**
- Seven columns labelled "Mo", "Di", "Mi", "Do", "Fr", "Sa", "So" (no trailing dot).
- A dashed goal line at the height of 2000; the chart top is max(goal × 1.25, highest day), so a day of 2600 kcal reaches the top.
- Monday's bar is green (`kept`: a past day from 80 % of the goal up to the goal), Tuesday's red (`over`), today's in the primary color. The rings of the week strip have the same colors.
- The column of the selected day is highlighted (`on`).
- Future days have no bar.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_kept_days_are_green_in_the_strip_and_the_week_chart`, `nutrition_tracker/tests/test_ui.py::test_a_day_over_the_goal_is_red_in_all_marks` (colors)

### NT-OVW-012 — Week table rows, past and future days
**Priority:** P2   **Type:** Functional
**Preconditions:** Goal kcal 2000. Today is mid-week (e.g. Wednesday). Monday 1800 kcal, Tuesday 2600 kcal, Wednesday 500 kcal, nothing on later days.
**Steps:**
1. Open **Übersicht** → table under the chart.
**Expected:**
- Header "Tag", "kcal", "Differenz", "%"; 7 rows plus header (8 `tr`).
- Day column like "Mo., 21.12.".
- Monday: "1.800 / 2.000", "−200", "90 %". Tuesday: "2.600 / 2.000", "+600" in red, "130 %". Wednesday: "500 / 2.000", "−1.500", "25 %".
- Thursday–Sunday (future): row greyed (`mut`), kcal "–" with "/ 2.000", Differenz and % empty.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview` (row count only)

### NT-OVW-013 — Future day that already has entries
**Priority:** P3   **Type:** Edge case
**Preconditions:** Goal 2000. An entry of 500 kcal tomorrow (entered via day navigation), tomorrow in the same week.
**Steps:**
1. Open **Übersicht** on today.
**Expected:**
- Tomorrow's row is greyed but shows "500 / 2.000" (not "–"); Differenz and % stay empty.
- The 500 kcal count in "Gegessen" and in "Ø pro Tag" (tomorrow counts as a day with entries).
**Automated:** none (manual only)

### NT-OVW-014 — Week sums: Gegessen, Wochenziel, Übrig/Zu viel, Erreicht, Ø pro Tag
**Priority:** P1   **Type:** Functional
**Preconditions:** Goal kcal 500. Entries: today 370 kcal, one other day of the week 740 kcal.
**Steps:**
1. Open **Übersicht** and read the sums below the table.
**Expected:**
- "Gegessen 1.110 kcal", "Wochenziel 3.500 kcal" (7 × 500), "Übrig 2.390 kcal", "Erreicht 32 %".
- "Ø pro Tag 555 kcal" with "2 Tage mit Einträgen" (average over days with entries only, not over 7 days or elapsed days).
- With only one day with entries: "1 Tag mit Einträgen".
- When the week total exceeds 3.500 kcal: the label becomes "Zu viel" and the number is red.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview` (1.110 and 3.500); `nutrition_tracker/tests/test_recipes.py::test_week_sums_per_day_from_monday` (API sums)

### NT-OVW-015 — Week without any entries
**Priority:** P3   **Type:** Edge case
**Preconditions:** Goal 2000. Navigate to a week with no entries (e.g. 3 weeks ago, online).
**Steps:**
1. Open **Übersicht** on a day of that week.
**Expected:**
- "Gegessen 0 kcal", "Übrig 14.000 kcal", "Erreicht 0 %".
- "Ø pro Tag –" with "0 Tage mit Einträgen" (no "NaN", no division error).
- All seven rings empty; chart bars empty with the goal line visible.
**Automated:** none (manual only)

### NT-OVW-016 — Week strip: rings and tapping a day
**Priority:** P1   **Type:** Functional
**Preconditions:** Goal 500. Entries today (370 kcal) and on another day this week (740 kcal).
**Steps:**
1. Open **Übersicht**.
2. Tap the ring of the other day.
3. Switch to **Tagebuch**.
**Expected:**
- Seven buttons Monday to Sunday; today has the `today` marker; the selected day has `aria-pressed="true"`.
- Each button's label/tooltip is e.g. "Montag, 21. Dezember: 740 kcal, über dem Ziel" for a day over the goal and "…: 450 kcal, Ziel eingehalten" for a kept past day (from 80 % of the goal up to the goal, green ring); today below the goal and a past day below 80 % say only "…: 370 kcal"; a day without entries says "…: nichts eingetragen".
- After step 2 the gauge shows that day: "240 kcal zu viel".
- After step 3 the Tagebuch shows the same day (state is shared): summary "240 kcal zu viel".
**Automated:** `nutrition_tracker/tests/test_ui.py::test_week_strip_and_overview`, `::test_the_labels_of_the_week_strip_say_kept_and_over`

### NT-OVW-017 — Day navigation: arrows, date picker, Zu heute
**Priority:** P1   **Type:** Functional
**Preconditions:** Online, today shown.
**Steps:**
1. On **Übersicht**, tap the arrow **Tag davor** twice.
2. Tap the day label in the middle and pick a date in another month.
3. Tap **Zu heute**.
**Expected:**
- Step 1: label "Gestern" with the long date under it, then the weekday name (e.g. "Montag") with "21. Dezember"; the week strip and week block follow the shown day's week.
- Step 2: the native date picker opens; the chosen day and its Monday–Sunday week are shown.
- **Zu heute** is only shown when a day other than today is shown; it returns to "Heute".
- Tag danach from today shows "Morgen".
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_js_the_day_in_words`

### NT-OVW-018 — Year boundary and the year in the label
**Priority:** P2   **Type:** Edge case
**Preconditions:** Entries on 2026-12-31 and 2027-01-01. Today in 2026.
**Steps:**
1. Navigate to 2027-01-01 (date picker).
2. Look at the week strip and the week table.
**Expected:**
- Label "Freitag" with "1. Januar 2027" (the year is shown because it isn't this year); a 2026 day shows no year.
- The week is Monday 28.12.2026 to Sunday 03.01.2027 across the year; sums include both years' days.
- `GET api/week?day=2027-01-01` returns `start` "2026-12-28".
**Automated:** none (manual only)

### NT-OVW-019 — Week across a DST change
**Priority:** P2   **Type:** Edge case
**Preconditions:** Device time zone Europe/Berlin. Entries in the week of the clock change (e.g. Mon 2027-03-22 to Sun 2027-03-28, change on Sunday 28 March) including one at 23:30 on Saturday and one at 00:30 on Sunday.
**Steps:**
1. Open **Übersicht** on 2027-03-28 and step with **Tag davor**/**Tag danach** across the change.
2. Repeat for the October change (week of Sunday 2027-10-31).
**Expected:**
- Exactly seven days Monday–Sunday, no day missing or doubled, labels match the calendar.
- **Tag danach** from Saturday goes to Sunday and then to Monday of the next week (no skipped day).
- Entries count on the day they were entered on (day is stored as a date, not a timestamp).
**Automated:** none (manual only)

### NT-OVW-020 — Week sums equal the API
**Priority:** P2   **Type:** Regression
**Preconditions:** Several entries with decimals across the current week (e.g. 33 g Haferflocken = 122.1 kcal).
**Steps:**
1. Read the week sums on **Übersicht**.
2. Call `GET api/week?day=<today>` with Anna's session.
**Expected:**
- Per-day kcal and the week total on screen equal the API's `days[].kcal` and `totals.kcal` (both round each sum to 0.1; the screen shows whole numbers).
- `count` per day matches; deleted entries are not counted.
**Automated:** partial: `nutrition_tracker/tests/test_recipes.py::test_week_sums_per_day_from_monday`

### NT-OVW-021 — Week and overview are private per person
**Priority:** P1   **Type:** Security
**Preconditions:** Anna has entries this week; Ben has none.
**Steps:**
1. Open the add-on as Ben → **Übersicht**.
2. Call `GET api/week?day=<today>` with Ben's session.
**Expected:**
- Ben sees 0 kcal everywhere, empty rings, "0 Tage mit Einträgen".
- The API returns `totals.kcal` 0 for Ben; Anna's goals are not shown to Ben.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_week_is_private`

### NT-OVW-022 — Goal change shows at once
**Priority:** P2   **Type:** Functional
**Preconditions:** Goal kcal 2000, entries today.
**Steps:**
1. **Profil** → change kcal goal to 1500 → **Speichern**.
2. Open **Übersicht**.
**Expected:**
- Gauge "von 1.500 kcal", week goal "10.500 kcal", goal line and rings recomputed for 1500.
- Past days' Differenz, % and colors use the new goal (goals are not stored per day): a green day can turn red.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_goals_in_the_profile_show_in_the_diary`, `::test_a_new_kcal_goal_judges_past_days_again`

### NT-OVW-023 — Page left open overnight
**Priority:** P2   **Type:** Edge case
**Preconditions:** Companion app or browser tab open on **Übersicht** showing today, shortly before midnight.
**Steps:**
1. Leave the page open past midnight (or fake the clock), wait up to 15 s or bring the app to the foreground.
**Expected:**
- The view moves to the new day: label "Heute" (not "Gestern"); the week strip moves to the new week on Monday 00:00.
- If another day than today was shown, it stays on that day.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_diary_left_open_overnight_moves_on_to_the_new_day`

### NT-OVW-024 — Phone layout 390 px
**Priority:** P2   **Type:** UX
**Preconditions:** 390 px viewport, goals set, a week with large numbers (e.g. 12.345 kcal week total, a day with "+1.234").
**Steps:**
1. Open **Übersicht** and scroll through all blocks; switch HA theme light/dark.
**Expected:**
- No horizontal scrolling; the week strip's seven rings fit one row; the day table's four columns fit without overlapping text.
- The week-sum boxes wrap cleanly; numbers are not cut off.
- Colors follow the HA theme in light and dark mode (no hard-coded colors); red over-states are readable in both.
**Automated:** none (manual only)

### NT-OVW-025 — Overview for a day not on the phone while offline
**Priority:** P2   **Type:** Negative
**Preconditions:** App opened online, then offline (DevTools "Offline"). A day 40 days ago that was never opened, with entries on the server.
**Steps:**
1. On **Tagebuch**, pick that day.
2. Switch to **Übersicht** for the same day.
3. Go back online.
**Expected:**
- Steps 1 and 2: both pages show "Dieser Tag ist nicht auf dem Handy gespeichert. Was schon eingetragen ist, erscheint, sobald Home Assistant erreichbar ist."
- Übersicht shows no gauge, no "Nährwertverteilung" and no "Deine Woche" (nothing of that week is on the phone), so no "0 kcal" and no "noch 2.000 kcal".
- The rings of the week strip are dashed, and their labels say "…: nicht auf dem Handy gespeichert".
- Step 3: the day's values appear.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_offline_overview_of_a_day_not_on_the_phone_says_so`, `nutrition_tracker/tests/test_ui.py::test_offline_overview_week_sums_only_when_the_whole_week_is_on_the_phone`, `nutrition_tracker/tests/test_ui.py::test_offline_days_not_on_the_phone_are_marked_in_the_chart_and_the_strip`

### NT-OVW-026 — Kept days in Home Assistant's themes
**Priority:** P2   **Type:** UX
**Preconditions:** Real Home Assistant on a phone (Companion app). Goal kcal 2000. This week or last week: a past day with 1700 kcal (kept), one with 2400 kcal, one with 500 kcal; today 1000 kcal.
**Steps:**
1. Open **Übersicht** in HA's default theme, light, and choose the 1700 kcal day.
2. Switch to **Tagebuch**.
3. Repeat in dark mode and in a custom theme that sets its own `success-color` (and one whose primary color is green).
4. With TalkBack or VoiceOver, move over the days of the week strip.
**Expected:**
- Ring, bar in "Deine Woche", gauge and the Tagebuch's kcal bar of the 1700 kcal day have the theme's success color; the 2400 kcal day is red, the 500 kcal day and today have the primary color.
- Green, primary color and red are easy to tell apart on the ring's thin line in light and dark mode, also for the paler bars of days that aren't chosen. With a green primary color, kept and not completed days look alike; the labels and the table still tell them apart.
- The gauge above the green Kohlenhydrate bar stays understandable.
- The screen reader reads "…, Ziel eingehalten" and "…, über dem Ziel".
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_kept_marks_are_drawn_in_the_themes_success_color`, `::test_the_labels_of_the_week_strip_say_kept_and_over`
