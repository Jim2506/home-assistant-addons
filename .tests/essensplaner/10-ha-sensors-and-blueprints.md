# HA sensors and blueprints

**Scope:** The sensors `sensor.essensplaner_heute` and `sensor.essensplaner_morgen` (option `plan_sensors`, label „Plan als Sensoren“; decisions 0031, 0032, 0036, 0046, 0055), published as MQTT discovery entities when the Mosquitto add-on is present and as plain REST states otherwise (shared `ha_states.py`), and the three Essensplaner blueprints in `blueprints/automation/essensplaner/` („Was gibt es heute?“, „Ans Auftauen erinnern“, „Timer abgelaufen“). Sources: `meal_planner/app/ha_sensors.py`, `ha_states.py`, `plan.py` (`plan_of_day`), `main.py`, `blueprints/automation/essensplaner/*.yaml`, DOCS.md sections „Plan in Home Assistant“ and „Fertige Automationen“.

**Preconditions / test data**
- **Real Home Assistant install** with the add-on (sensors run only with `SUPERVISOR_TOKEN`). HA **Developer tools → States** to inspect state and attributes.
- For MQTT cases: **Mosquitto broker add-on** installed and running with the **MQTT integration** configured. For REST cases: Mosquitto not installed (or stopped and > 5 min passed).
- **HA Companion app** on a phone, registered as a `mobile_app` device, for the blueprint notifications.
- Plan for today: „Linsensuppe“ (Mittag, 4 servings), „Chili“ leftovers („Reste vom …“, Abend, 2 servings), an entry without recipe „Essen bei Oma“ (no slot).
- Plan for tomorrow: „Bolognese“ (Abend) with ingredients „Hackfleisch“ (Fleisch & Fisch), „Erbsen“ (Tiefkühl), „Parmesan“ (Milch, Käse & Eier); freezer mark „Hackfleisch“ on that entry.
- `plan_sensors: true` (default) unless stated.

---

### MP-HA-001 — Sensors exist with state and attributes
**Priority:** P1   **Type:** Integration
**Preconditions:** Plan data above; add-on started.
**Steps:**
1. Open Developer tools → States, filter „essensplaner“.
**Expected:**
- `sensor.essensplaner_heute` state „Linsensuppe, Chili, Essen bei Oma“ (titles in planner order: Frühstück, Mittag, Abend, then without slot), icon `mdi:silverware-fork-knife`, friendly name „Essensplaner heute“.
- Attributes: `date` (today ISO), `count: 3`, `meals` = list of `{title, meal, servings, leftover, frozen, meat_fish, thaw}` (entry without recipe: `servings: null`, `meal: null`), plus merged `frozen`, `meat_fish`, `thaw` lists for the day.
- `sensor.essensplaner_morgen` state „Bolognese“, `frozen: ["Erbsen"]`, `meat_fish: ["Hackfleisch"]`, `thaw: ["Hackfleisch"]`.
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_publishes_today_and_tomorrow`, `meal_planner/tests/test_ha_sensors.py::test_plan_of_day_feeds_the_sensors`, `meal_planner/tests/test_ha_sensors.py::test_what_to_thaw_for_a_day`, `meal_planner/tests/test_ha_sensors.py::test_marked_freezer_ingredients_in_the_sensors`

### MP-HA-002 — Nothing planned and very long states
**Priority:** P2   **Type:** Edge case
**Preconditions:** No entries tomorrow; today 20 entries with long titles.
**Steps:**
1. Inspect both sensors.
**Expected:**
- Tomorrow: state „Nichts geplant“, `meals: []`, `count: 0`.
- Today: state cut to 255 characters ending with „…“; all meals still in the `meals` attribute.
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_state_lists_titles_or_says_nothing_planned`

### MP-HA-003 — Leftover days and entries without recipe have no thaw data
**Priority:** P2   **Type:** Functional
**Preconditions:** Today's „Chili“ leftover day of a cook day yesterday whose recipe has „Hackfleisch“; freezer mark on the cook day.
**Steps:**
1. Inspect `sensor.essensplaner_heute` → `meals`.
**Expected:**
- Chili: `leftover: true`, `frozen: []`, `meat_fish: []`, `thaw: []`.
- Essen bei Oma: `frozen`, `meat_fish`, `thaw` empty.
**Automated:** `meal_planner/tests/test_api.py::test_plan_entry_without_recipe_in_the_sensors`, `meal_planner/tests/test_ha_sensors.py::test_what_to_thaw_for_a_day`

### MP-HA-004 — Sensors update after changes
**Priority:** P1   **Type:** Integration
**Preconditions:** Sensors present.
**Steps:**
1. In the planner add a recipe for tomorrow; move today's Linsensuppe to tomorrow; remove an entry; swap one („Anderes Rezept“); edit a recipe title in its editor.
2. Merge two ingredient names used in tomorrow's recipe; change the category of one of its ingredients on the shopping list; restore a backup.
3. Watch the states after each step.
**Expected:**
- Each change appears within a few seconds, wherever it was made: every successful change through the API wakes the publisher. Several changes in quick succession are published together.
- Recipes tidied in the background (bulk run, batch) update the sensors too.
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_publishes_again_after_a_change`, `meal_planner/tests/test_ha_sensors.py::test_changes_wake_the_sensors`, `meal_planner/tests/test_api.py::test_every_change_wakes_the_plan_sensors`, `meal_planner/tests/test_cleanup.py::test_a_tidied_recipe_saved_in_the_background_wakes_the_plan_sensors`

### MP-HA-005 — Day change at midnight
**Priority:** P1   **Type:** Edge case
**Preconditions:** Entries today and tomorrow and the day after; add-on time zone matches HA's (Settings → System → General).
**Steps:**
1. Observe the sensors across midnight (or change the HA host's time in a test system).
**Expected:**
- Within about one minute after local midnight: `heute` shows the former `morgen`, `morgen` shows the day after; `date` attributes move by one day.
- Repeat on a DST change night: no day is skipped or doubled.
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_publishes_again_when_the_day_changes`

### MP-HA-006 — MQTT entities with Mosquitto
**Priority:** P1   **Type:** Integration
**Preconditions:** Mosquitto + MQTT integration; previously REST states existed.
**Steps:**
1. Install/start Mosquitto; wait up to 5 minutes (+1 min check).
2. Open Settings → Devices → „Essensplaner“.
3. Rename `sensor.essensplaner_heute`'s display name, assign an area, then restart HA Core.
**Expected:**
- Log line „sensors as MQTT entities (broker <host>:<port>)“.
- Device „Essensplaner“ (model „Home Assistant add-on“) with entities „Heute“ and „Morgen“; entity ids stay `sensor.essensplaner_heute` / `_morgen` (old REST state deleted first, so no `_2` suffix).
- Entities have a unique ID (renamable, area assignable); after HA's restart they are there at once with their last state (retained on the broker).
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_with_mosquitto_both_days_are_entities_of_one_device`, `meal_planner/tests/test_ha_states.py::test_an_entity_with_unique_id_device_and_its_old_entity_id`, `meal_planner/tests/test_ha_states.py::test_mqtt_when_the_supervisor_names_a_broker_else_rest`

### MP-HA-007 — REST states without Mosquitto and HA restart
**Priority:** P1   **Type:** Integration
**Preconditions:** No Mosquitto.
**Steps:**
1. Check the states exist.
2. Restart HA Core; check the states immediately and again after 60 s.
**Expected:**
- Plain states without unique ID (no device; HA shows "cannot be managed from the UI").
- Right after the restart they are missing; within ≤ 60 s the add-on detects it and publishes again.
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_publishes_again_when_home_assistant_lost_the_states`, `meal_planner/tests/test_ha_states.py::test_plain_states_send_only_state_and_attributes`

### MP-HA-008 — Mosquitto removed or broker unreachable
**Priority:** P2   **Type:** Negative
**Preconditions:** MQTT mode active.
**Steps:**
1. Stop Mosquitto; change a plan entry.
2. Uninstall Mosquitto; wait 6 minutes.
**Expected:**
- While the broker is down publishing fails: log „publishing plan sensors failed: …“ once per attempt; the planner keeps working; the publish is retried at the next check (≤ 60 s).
- After the Supervisor no longer names a broker (≤ 5 min), log „sensors through the REST API (no MQTT broker)“ and REST states appear.
**Automated:** `meal_planner/tests/test_ha_sensors.py::test_failed_publish_does_not_stop_the_loop`, `meal_planner/tests/test_ha_sensors.py::test_a_failed_publish_is_retried_at_the_next_check`, `meal_planner/tests/test_ha_states.py::test_a_batch_is_one_connection_and_is_sent_whole_again_after_a_failure`

### MP-HA-009 — Option `plan_sensors` off
**Priority:** P2   **Type:** Functional
**Preconditions:** Sensors exist (once in MQTT mode, once in REST mode).
**Steps:**
1. Set „Plan als Sensoren“ off; restart the add-on; look at the states and the log; change the plan.
2. Restart the add-on again.
3. Set the option on; restart the add-on.
**Expected:**
- Step 1: both sensors are gone from HA shortly after the start, in either mode (in MQTT mode also from the device „Essensplaner“); the log says „plan sensors removed (option plan_sensors off)“. Changing the plan doesn't bring them back.
- Step 2: nothing is removed again, no log line about it.
- Step 3: both sensors are back with the current plan.
- If HA or the Supervisor doesn't answer in step 1, the log says „removing the plan sensors failed“ and the next start tries again.
**Automated:** partial: `meal_planner/tests/test_ha_sensors.py::test_switched_off_the_sensors_are_removed_once`, `meal_planner/tests/test_ha_sensors.py::test_without_mosquitto_the_plain_states_are_deleted_and_a_failure_is_tried_again`, `meal_planner/tests/test_ha_sensors.py::test_a_supervisor_error_at_removal_is_tried_again_and_reaches_the_mqtt_entities` (faked HA)

### MP-HA-010 — Sensors and the add-on's time zone
**Priority:** P2   **Type:** Edge case
**Preconditions:** HA time zone Europe/Berlin; check between 00:00 and 01:00/02:00 local time.
**Steps:**
1. Compare `date` of `sensor.essensplaner_heute` with the local date and with the planner's „Heute“.
**Expected:**
- They match (the add-on gets `TZ` from the Supervisor); a mismatch would show yesterday's meals as „heute“ after midnight.
**Automated:** none (manual only)

### MP-HA-011 — Blueprint import
**Priority:** P2   **Type:** Integration
**Preconditions:** HA reachable via My Home Assistant links; internet access.
**Steps:**
1. Use the three „Blueprint übernehmen“ links in DOCS.md.
2. Open Settings → Automations & Scenes → Blueprints.
**Expected:**
- „Essensplaner: Was gibt es heute?“, „Essensplaner: Ans Auftauen erinnern“, „Essensplaner: Timer abgelaufen“ are imported (source URL `…/blueprints/automation/essensplaner/<file>.yaml`), German names/descriptions, inputs: **Handy** (only mobile_app devices), **Uhrzeit** (default 08:00 / 20:00), **Immer an Fleisch und Fisch erinnern** (default off) for the thaw blueprint.
**Automated:** `meal_planner/tests/test_blueprints.py::test_there_are_blueprints`, `meal_planner/tests/test_blueprints.py::test_blueprint_is_complete`

### MP-HA-012 — „Was gibt es heute?“ notification
**Priority:** P2   **Type:** Integration
**Preconditions:** Automation from the blueprint with the phone and a time 2 minutes ahead; today's plan as in the test data.
**Steps:**
1. Wait for the time.
2. Repeat on a day with nothing planned; and with the add-on stopped (sensor `unavailable`/missing).
**Expected:**
- Notification title „Heute gibt es“, message „Mittag: Linsensuppe · Abend: Chili (Reste) · Essen bei Oma“ (slot prefix only when set, „(Reste)“ for leftover days).
- Nothing planned (state „Nichts geplant“), `unknown` or `unavailable`: no notification.
**Automated:** partial: `meal_planner/tests/test_blueprints.py::test_blueprint_uses_the_add_ons_sensors` (static check only)

### MP-HA-013 — „Ans Auftauen erinnern“ notification
**Priority:** P2   **Type:** Integration
**Preconditions:** Automation from the blueprint; tomorrow as in the test data; time 2 minutes ahead.
**Steps:**
1. Run with „Immer an Fleisch und Fisch erinnern“ off.
2. Remove the freezer mark from Bolognese; run again.
3. Switch the option on; run again.
4. Plan tomorrow only a leftover day and an entry without recipe; run again.
**Expected:**
- 1: title „Für morgen auftauen“, message „Hackfleisch, Erbsen (Bolognese)“ (marked + Tiefkühl, duplicates removed).
- 2: „Erbsen (Bolognese)“.
- 3: „Erbsen, Hackfleisch (Bolognese)“ (meat added).
- 4: no notification (nothing to thaw).
**Automated:** partial: `meal_planner/tests/test_blueprints.py::test_blueprint_uses_the_add_ons_sensors` (static check only)

### MP-HA-014 — „Timer abgelaufen“ notification
**Priority:** P3   **Type:** Integration
**Preconditions:** Automation from the blueprint; Kochmodus timer of 1 minute started from a recipe step; app then closed and phone locked.
**Steps:**
1. Wait for the timer to end; start two timers ending at the same time.
**Expected:**
- Notification title „Timer abgelaufen“, message e.g. „Timer 1 Min. ist abgelaufen – <Rezepttitel>.“ (without recipe: no dash part).
- Two timers give two notifications (mode `queued`).
- The event `essensplaner_timer_finished` is visible in Developer tools → Events.
**Automated:** partial: `meal_planner/tests/test_blueprints.py::test_the_timer_blueprint_listens_to_the_add_ons_event`

### MP-HA-015 — Blueprints without sensors
**Priority:** P3   **Type:** Negative
**Preconditions:** `plan_sensors` off and the add-on restarted, so the sensors are gone (MP-HA-009).
**Steps:**
1. Trigger „Was gibt es heute?“ and „Ans Auftauen erinnern“ via **Run actions** / at their time.
**Expected:**
- „Was gibt es heute?“: condition fails on `unknown` → no notification, no error trace beyond the condition.
- „Ans Auftauen erinnern“: attributes missing → `thaw` empty → no notification.
**Automated:** none (manual only)

### MP-HA-016 — Sensor values used on a dashboard and via Assist
**Priority:** P3   **Type:** UX
**Preconditions:** MQTT mode.
**Steps:**
1. Add an **Entität** card for `sensor.essensplaner_heute`; ask Assist „Was ist der Status von Essensplaner Heute?“.
**Expected:**
- Card shows the dish list or „Nichts geplant“ with the fork-and-knife icon; Assist reads the state. German umlauts in titles display correctly (payload sent as UTF-8, `ensure_ascii=False`).
**Automated:** none (manual only)
