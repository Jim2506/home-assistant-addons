# Cooking mode and timers

**Scope:** The cooking mode (`views/cook.js`): steps one at a time, swiping, ingredients for the chosen servings, keeping the screen on (Wake Lock or the muted `media/awake.mp4` loop), „Gegessen“ on the last step when the Ernährungstagebuch is linked; cooking timers from durations in a step, adjusting and stopping them, the timer bar outside the cooking mode, timers across reloads, devices and add-on restarts (`app/timers.py`, `routes/timers.py`), and the HA event `essensplaner_timer_finished` with the „Timer abgelaufen“ blueprint.

**Preconditions / test data:**
- Essensplaner 0.42.3 in HA; phone (390 px) in the Companion app and a kitchen tablet/browser, both logged in (different HA users for the event's user fields).
- Recipe C „Testcurry“ (4 servings) with steps: 1 „Zwiebeln 5 Minuten anbraten.“, 2 „10–15 Min. köcheln lassen.“, 3 „1 Std. ruhen lassen oder 30 Sekunden pürieren.“, 4 „Mit 1,5 Stunden Garzeit im Ofen.“, 5 „Servieren.“; a note „Weniger Salz“; a recipe without steps.
- For HA cases: the „Timer abgelaufen“ blueprint imported and set up for the phone; Developer Tools → Events listening to `essensplaner_timer_finished`.
- HA opened once over https and once over plain http (e.g. `http://homeassistant.local:8123`).

---

### MP-COOK-001 — Start the cooking mode and step through
**Priority:** P1   **Type:** Functional
**Preconditions:** C open in the recipe sheet.
**Steps:**
1. Tap „Kochmodus“ next to „Zubereitung“.
2. Tap „Weiter“ through all steps, then „Zurück“ once.
3. On the last step tap „Fertig“.
**Expected:**
- Full-screen sheet with ✕ („Kochmodus beenden“), „Schritt 1 von 5“, title, the note, the step in large type, „Zutaten für 4 Portionen“ (collapsed), „Der Bildschirm bleibt an, solange der Kochmodus offen ist.“
- „Zurück“ disabled on step 1; on the last step „Weiter“ is replaced by „Fertig“.
- „Fertig“ returns to the recipe sheet with the same servings.
**Automated:** `meal_planner/tests/test_ui.py::test_cooking_mode_steps`

### MP-COOK-002 — Cooking mode uses the scaled servings
**Priority:** P2   **Type:** Functional
**Preconditions:** C open; set 6 servings with +.
**Steps:**
1. „Kochmodus“ → open „Zutaten für 6 Portionen“.
2. Go to the next step.
3. Close with ✕; check the recipe sheet's servings.
**Expected:**
- Amounts scaled by 6/4 (one decimal, German comma), preparation hints in small type.
- The ingredients stay open on the next step.
- Back on the sheet: still 6 Portionen.
**Automated:** `meal_planner/tests/test_ui.py::test_cooking_mode_keeps_ingredients_open_and_adjusts_timers`

### MP-COOK-003 — Recipe without steps
**Priority:** P3   **Type:** Edge case
**Preconditions:** A recipe with ingredients but no steps.
**Steps:**
1. Open it.
**Expected:**
- No „Zubereitung“ heading and no „Kochmodus“ button. (Via a stale page the action shows the toast „Dieses Rezept hat keine Schritte.“)
**Automated:** none (manual only)

### MP-COOK-004 — Swipe between steps
**Priority:** P2   **Type:** UX
**Preconditions:** Cooking mode of C on a touch phone.
**Steps:**
1. Swipe left on the step text (≥ 60 px, mostly horizontal).
2. Swipe right.
3. Swipe left on the timer chips, on the open ingredient list and on a button.
4. Scroll vertically with a slight horizontal movement.
5. Swipe right on step 1 / left on the last step.
**Expected:**
- Left = next step, right = previous step.
- Swipes starting on buttons, the ingredients or the timer controls do nothing; vertical scrolling does not change the step; nothing happens beyond the first/last step.
**Automated:** `meal_planner/tests/test_ui.py::test_swiping_changes_the_cooking_step`

### MP-COOK-005 — Timer buttons from durations in a step
**Priority:** P1   **Type:** Functional
**Preconditions:** Cooking mode of C.
**Steps:**
1. Step 1: read the chips.
2. Step 2: read the chips.
3. Step 3 and step 4: read the chips.
**Expected:**
- Step 1: „Timer 5 Min.“
- Step 2 („10–15 Min.“): two chips „Timer 10 Min.“ and „Timer 15 Min.“
- Step 3: „Timer 1 Std.“ and „Timer 30 Sek.“; step 4: „Timer 1,5 Std.“ (90 min)
- A step without a duration has no chips; words like „Minutenlang“ don't create a timer.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_cooking_timer`

### MP-COOK-006 — Run a timer to the end
**Priority:** P1   **Type:** Functional
**Preconditions:** Cooking mode of C; phone not muted, vibration on (Android).
**Steps:**
1. Step 1: tap „Timer 5 Min.“ (for a quick test use a recipe step „1 Minute warten“).
2. Go to the next step; wait until it ends.
**Expected:**
- Under the step a timer row with countdown „m:ss“, „−1 Min.“, „+1 Min.“, „+5 Min.“ and ✕.
- It keeps running on the next step.
- At the end: three 880 Hz beeps, vibration pattern, toast „Timer „1 Min.“ ist abgelaufen.“ for 15 s; the row disappears.
**Automated:** `meal_planner/tests/test_ui.py::test_cooking_timer`

### MP-COOK-007 — Adjust and stop a timer
**Priority:** P2   **Type:** Functional
**Preconditions:** A 10 min timer running.
**Steps:**
1. Tap „+5 Min.“, „+1 Min.“, „−1 Min.“.
2. With 30 s left tap „−1 Min.“.
3. Tap ✕ („Timer 10 Min. beenden“).
**Expected:**
- Step 1: countdown +5, +1, −1 minute.
- Step 2: never below 5 s left (it ends 5 s later and rings).
- Step 3: removed at once, no ring; the server forgets it.
**Automated:** `meal_planner/tests/test_ui.py::test_cooking_mode_keeps_ingredients_open_and_adjusts_timers`

### MP-COOK-008 — Several timers at once
**Priority:** P2   **Type:** Edge case
**Preconditions:** Cooking mode of C.
**Steps:**
1. Start „Timer 10 Min.“ and „Timer 15 Min.“ on step 2 and „Timer 30 Sek.“ on step 3.
2. Close the cooking mode.
**Expected:**
- All three rows show, each with its own controls; each rings separately.
- Outside the cooking mode: a strip at the top with three chips sorted as started, pushing the page down (nothing covered); tapping a chip stops that timer.
**Automated:** none (manual only)

### MP-COOK-009 — Timer bar outside the cooking mode and after a reload
**Priority:** P1   **Type:** Functional
**Preconditions:** A 3 min timer running.
**Steps:**
1. Close the cooking mode; switch to „Planer“ and „Einkaufsliste“.
2. Reload the app.
3. Reopen the cooking mode.
**Expected:**
- The timer strip is on every page, counting down.
- After reload it is still there with the right remaining time (kept in `localStorage`).
- In the cooking mode the strip is hidden and the row shows under the step instead.
**Automated:** `meal_planner/tests/test_ui.py::test_timer_survives_a_reload`

### MP-COOK-010 — Timer ended while the app was closed
**Priority:** P2   **Type:** Edge case
**Preconditions:** A 1 min timer.
**Steps:**
1. Start it and close the Companion app (or switch to another app) for 2 minutes.
2. Reopen the Essensplaner.
**Expected:**
- It rings immediately on return with the toast „Timer „1 Min.“ ist abgelaufen.“ and disappears.
- If the blueprint is set up, the phone got the HA notification at the end time (see MP-COOK-013).
**Automated:** `meal_planner/tests/test_ui.py::test_timer_that_ended_while_closed_rings_on_return`

### MP-COOK-011 — Timer shared across devices
**Priority:** P1   **Type:** Integration
**Preconditions:** Phone and tablet both open the Essensplaner (any page, visible).
**Steps:**
1. On the phone start a 5 min timer.
2. Within 15 s check the tablet.
3. On the tablet tap „+5 Min.“ (in the cooking mode) or stop the chip.
4. Check the phone within 15 s.
**Expected:**
- The tablet shows the timer with about the same remaining time (sync every 15 s and when the page becomes visible).
- A change or stop on one device reaches the other; a timer about to end (within 2 s) is not removed, so both ring.
- Both devices ring at the end.
**Automated:** `meal_planner/tests/test_ui.py::test_a_timer_started_on_another_device_runs_here_too`; `meal_planner/tests/test_ui.py::test_js_timers_of_other_devices_are_merged`; `meal_planner/tests/test_timers.py::test_every_page_gets_the_running_timers`

### MP-COOK-012 — Timer started offline
**Priority:** P3   **Type:** Edge case
**Preconditions:** Phone; tablet online.
**Steps:**
1. Switch the phone to airplane mode; start a 3 min timer.
2. Switch airplane mode off after 30 s; wait up to 15 s.
**Expected:**
- The timer runs and rings on the phone even offline.
- Once online it is reported to the server and appears on the tablet with the right remaining time.
**Automated:** none (manual only)

### MP-COOK-013 — HA event and „Timer abgelaufen“ blueprint
**Priority:** P1   **Type:** Integration
**Preconditions:** Real HA install; blueprint automation for the phone; Developer Tools listening to `essensplaner_timer_finished`.
**Steps:**
1. Start a 1 min timer on the phone in the cooking mode of „Testcurry“.
2. Lock the phone.
3. Wait for the end.
**Expected:**
- The event fires once at the end with `label` „1 Min.“, `recipe` „Testcurry“, `user_id` and `user_name` of the HA user who started it.
- The phone receives a notification like „Timer 1 Min. ist abgelaufen – Testcurry“ while locked.
- A timer stopped or changed before the end fires no event for the old end.
**Automated:** `meal_planner/tests/test_timers.py::test_a_timer_that_ends_fires_the_event`; `meal_planner/tests/test_timers.py::test_the_event_goes_to_ha`; `meal_planner/tests/test_timers.py::test_a_stopped_or_restarted_timer_does_not_fire`; `meal_planner/tests/test_ui.py::test_cooking_timers_are_reported_to_the_server`

### MP-COOK-014 — Timer survives an add-on restart
**Priority:** P2   **Type:** Integration
**Preconditions:** Real HA install.
**Steps:**
1. Start a 5 min timer; restart the add-on after 1 minute.
2. After the add-on is back, check the phone and the tablet.
3. Start a 2 min timer, stop the add-on for 5 minutes, start it again.
4. Repeat with the add-on stopped for 20 minutes.
**Expected:**
- Step 2: the timer still runs on both devices with the correct remaining time; it fires the HA event at its end.
- Step 3: the event fires right after the start (ended at most 15 minutes ago).
- Step 4: no event (more than 15 minutes late); the phone still rings when opened.
**Automated:** `meal_planner/tests/test_timers.py::test_timers_run_on_after_a_restart`; `meal_planner/tests/test_timers.py::test_a_timer_that_ended_during_a_restart_is_still_reported_if_not_too_late`

### MP-COOK-015 — Timers outside HA
**Priority:** P3   **Type:** Functional
**Preconditions:** Local run (`uvicorn app.main:app`), no `SUPERVISOR_TOKEN`.
**Steps:**
1. Start a timer in two browser tabs/devices.
**Expected:**
- Timers sync across pages; no event is sent (`PUT api/timers/<key>` answers `notify: false`).
**Automated:** `meal_planner/tests/test_timers.py::test_outside_ha_nobody_is_notified_but_the_pages_see_the_timer`

### MP-COOK-016 — Timer API limits
**Priority:** P2   **Type:** Negative
**Preconditions:** API client.
**Steps:**
1. Start 21 timers with different keys.
2. `PUT api/timers/<key>` with `seconds` 0, `seconds` 86401, an empty `label`, a label of 41 characters, a key of 7 characters or with `/`.
**Expected:**
- 21st: 429 „Es laufen schon zu viele Timer.“ (max. 20 for the whole add-on). In the UI the timer still rings locally, silently without server copy.
- Invalid fields: 422 („Ungültige Eingabe: Dauer“, „… Bezeichnung“); invalid key: 422/404, nothing stored.
**Automated:** `meal_planner/tests/test_timers.py::test_too_many_timers_answer_429`; `meal_planner/tests/test_timers.py::test_odd_timers_are_refused`

### MP-COOK-017 — Screen stays on over https (Wake Lock)
**Priority:** P1   **Type:** Functional
**Preconditions:** HA opened over https; phone screen timeout 30 s.
**Steps:**
1. Open the cooking mode and don't touch the phone for 2 minutes.
2. Close the cooking mode and wait 1 minute.
3. Open the cooking mode, switch to another app and back, then wait.
**Expected:**
- Step 1: the screen stays on.
- Step 2: the screen dims/locks as usual.
- Step 3: the lock is taken again on return; the screen stays on.
**Automated:** none (manual only)

### MP-COOK-018 — Screen stays on over plain http (video fallback)
**Priority:** P2   **Type:** Functional
**Preconditions:** HA opened over http in the Companion app (no Wake Lock API); screen timeout 30 s.
**Steps:**
1. Open the cooking mode; wait 2 minutes.
2. Close the cooking mode; wait 1 minute.
**Expected:**
- Step 1: a hidden muted looping video (`media/awake.mp4`) plays and the screen stays on; no sound; nothing visible.
- Step 2: the video pauses and the screen times out normally.
**Automated:** `meal_planner/tests/test_ui.py::test_cooking_mode_keeps_the_screen_on_without_wake_lock`

### MP-COOK-019 — Closing the cooking mode quickly releases the lock
**Priority:** P3   **Type:** Regression
**Preconditions:** https.
**Steps:**
1. Tap „Kochmodus“ and immediately ✕ (or back gesture).
2. Wait 1 minute.
**Expected:**
- The screen times out normally (no lock kept after closing).
**Automated:** `meal_planner/tests/test_ui.py::test_cooking_mode_closed_while_the_screen_lock_is_asked_for_lets_it_go`

### MP-COOK-020 — „Gegessen“ on the last step
**Priority:** P2   **Type:** Integration
**Preconditions:** Ernährungstagebuch installed and running; recipe with kcal.
**Steps:**
1. Cooking mode → last step → „Gegessen“.
2. Stop the Ernährungstagebuch; reopen the cooking mode's last step.
**Expected:**
- Step 1: one portion is recorded in the diary of the person who tapped; the button only works once per tap.
- Step 2: no „Gegessen“ button, only „Fertig“.
**Automated:** `meal_planner/tests/test_ui.py::test_gegessen_in_the_planner_and_the_cooking_mode`; `meal_planner/tests/test_ui.py::test_without_the_ernaehrungstagebuch_there_is_no_gegessen`

### MP-COOK-021 — Back gesture and audio on iOS
**Priority:** P2   **Type:** UX
**Preconditions:** iPhone in the Companion app; Android phone.
**Steps:**
1. Open the cooking mode, start a timer; use the back gesture (Android) / ✕ (iOS).
2. Let the timer end while the page is shown.
**Expected:**
- Back closes only the cooking mode; the timer continues in the top strip.
- iOS plays the sound (the audio was unlocked by the tap that started the timer); a timer restored after a reload may be silent on iOS until the next tap — the toast still shows.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`

### MP-COOK-022 — Close the recipe while the cooking mode loads
**Priority:** P3   **Type:** Regression
**Preconditions:** Slow connection (dev tools: throttling); C open in the recipe sheet.
**Steps:**
1. Tap „Kochmodus“ and close the recipe at once (Escape or the back gesture).
2. Repeat and open another recipe at once.
**Expected:**
- Step 1: the cooking mode doesn't open, the screen may sleep. Step 2: the other recipe stays open.
**Automated:** `meal_planner/tests/test_ui.py::test_the_cooking_mode_stays_away_when_the_recipe_was_closed`

### MP-COOK-023 — Leave the cooking mode without a connection
**Priority:** P2   **Type:** Negative
**Preconditions:** Phone in the cooking mode of C, a timer running.
**Steps:**
1. Switch to airplane mode; tap „Fertig“ on the last step.
2. Tap ✕.
3. Online again: open the cooking mode, delete the recipe on another device, tap ✕.
**Expected:**
- Step 1: toast „Keine Verbindung zu Home Assistant …“; the cooking mode stays open and works on.
- Step 2: the same toast, and the cooking mode closes; the timer goes on in the strip at the top, the screen may sleep again, and one back gesture leaves the collection.
- Step 3: toast „Rezept nicht gefunden“; the cooking mode closes.
**Automated:** `meal_planner/tests/test_ui.py::test_the_cooking_mode_can_always_be_left`; `meal_planner/tests/test_ui.py::test_the_cooking_mode_goes_on_after_a_failed_fertig`
