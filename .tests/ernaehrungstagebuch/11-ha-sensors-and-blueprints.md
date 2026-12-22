# HA sensors per person and the reminder blueprint (Ernährungstagebuch)

**Scope:** Opt-in sensors of a person's day (decisions 0043, 0046, 0055): the switch in **Profil** → "In Home Assistant" (`views/profile.js`, `PUT api/sensors`, `routes/sensors.py`), what is published (`ha_sensors.py`, `sensor_feed.py`), when (`ha_states.Publisher`, middleware in `main.py`), how (MQTT discovery with the Mosquitto add-on, else REST states; shared `ha_states.py`), privacy between persons, and the blueprint `blueprints/automation/ernaehrungstagebuch/eintragen.yaml` ("Ernährungstagebuch: Ans Eintragen erinnern").

**Preconditions / test data:**
- **Real HA install** with the tracker add-on (`homeassistant_api: true`). Cases marked "Mosquitto" also need the Mosquitto broker add-on and the MQTT integration; cases marked "REST" need Mosquitto absent (or stopped for > 5 min, see NT-HA-020).
- HA users "Anna" (person entity `person.jona` with Anna's user linked, to test keys from the person entity) and "Ben" (person entity without linked user, or none). Display names "Anna" and "Ben".
- Anna's goals: kcal 2000, Eiweiß 100; Fett/Kohlenhydrate empty. Height 180 cm.
- Tools: HA **Developer tools → States**, **Settings → Devices & services → MQTT**, **History**, a phone with the Companion app for the blueprint. MQTT Explorer optional.
- The six sensors per person with key `k`: `sensor.ernaehrung_k_kcal_heute`, `_kcal_uebrig`, `_eiweiss_heute`, `_kohlenhydrate_heute`, `_fett_heute`, `_gewicht`.
- Publishing: right after a successful change (entries, measurements, profile, sensors, Gegessen?, backup restore), when the day changes, at least every 10 minutes; REST states are checked every 60 s.

---

### NT-HA-001 — Switch only shown inside HA and for an HA user
**Priority:** P1   **Type:** Security
**Preconditions:** (a) Add-on run locally without `SUPERVISOR_TOKEN`; (b) inside HA as Anna.
**Steps:**
1. Open **Profil** in (a) and (b).
**Expected:**
- (a): no "In Home Assistant" section; `GET api/profile` → `sensors.available` false.
- (b): section "In Home Assistant" with the switch **Meine Werte als Sensoren** ("kcal und Makros von heute, übrige kcal und das letzte Gewicht, für Dashboards und Automationen"), off, and the note "Sensoren kann jeder Benutzer dieses Home Assistant sehen. Das Tagebuch selbst bleibt privat."
**Automated:** `nutrition_tracker/tests/test_ui.py::test_no_sensor_switch_outside_home_assistant`, `nutrition_tracker/tests/test_sensors.py::test_sensors_are_off_until_switched_on`

### NT-HA-002 — Off by default: nothing is published
**Priority:** P1   **Type:** Security
**Preconditions:** Fresh install; Anna and Ben have entries; nobody switched on.
**Steps:**
1. Developer tools → States, filter "ernaehrung".
**Expected:**
- No `sensor.ernaehrung_*` entity exists; with Mosquitto no "Ernährung …" device.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_sensors_are_off_until_switched_on`

### NT-HA-003 — Switch on as Anna
**Priority:** P1   **Type:** Functional
**Preconditions:** Anna logged in; entries today: 100 g Haferflocken (370 kcal); weight 81 kg today.
**Steps:**
1. **Profil** → turn on **Meine Werte als Sensoren**.
2. Check Developer tools → States within a few seconds.
**Expected:**
- Toast "Sensoren angelegt"; the note now starts with "Sensoren: sensor.ernaehrung_jona_… (kcal_heute, kcal_uebrig, eiweiss_heute, kohlenhydrate_heute, fett_heute, gewicht)."
- Six entities `sensor.ernaehrung_jona_*` exist (key from Anna's person entity `person.jona`, not from her name).
- `kcal_heute` = 370, `kcal_uebrig` = 1630, `gewicht` = 81 with `bmi` 25.0.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_switching_on_publishes_the_day_of_that_person`, `nutrition_tracker/tests/test_ui.py::test_sensors_switched_on_and_off_in_the_profile`

### NT-HA-004 — States and attributes of each sensor
**Priority:** P1   **Type:** Functional
**Preconditions:** As NT-HA-003, plus some protein/carbs/fat today; 3 entries today.
**Steps:**
1. Inspect each entity's state and attributes.
**Expected:**
- `kcal_heute`: whole kcal (rounded); attributes `goal` 2000, `remaining` 2000 − kcal (rounded), `entries` 3, `unit_of_measurement` "kcal", `icon` "mdi:fire", `friendly_name` "Ernährung Anna kcal heute", `date` today (ISO), `person` "Anna", `state_class` "total", `last_reset` = today 00:00 local time with offset.
- `kcal_uebrig`: same as `remaining`, attribute `goal`, `state_class` "measurement", icon "mdi:fire-off", name "Ernährung Anna kcal übrig".
- `eiweiss_heute` / `kohlenhydrate_heute` / `fett_heute`: whole grams, unit "g", attribute `goal` (100 for Eiweiß, null for the others), `state_class` "total", names "Eiweiß heute", "Kohlenhydrate heute", "Fett heute".
- `gewicht`: latest weight in kg, `device_class` "weight", `measured` (its day), `bmi`, `state_class` "measurement".
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_states_of_a_day`, `nutrition_tracker/tests/test_sensors.py::test_daily_sums_keep_statistics_per_day`

### NT-HA-005 — No kcal goal and no weight
**Priority:** P2   **Type:** Edge case
**Preconditions:** Anna switched on; remove her kcal goal; a person without any weight.
**Steps:**
1. Save the profile without kcal goal; check the sensors.
**Expected:**
- `kcal_uebrig` = "unknown"; `kcal_heute` attributes `goal` and `remaining` null.
- Without any weight: `gewicht` = "unknown" with `measured`/`bmi` null. Without height: `bmi` null.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_states_of_a_day`

### NT-HA-006 — Over the goal: negative remaining
**Priority:** P2   **Type:** Edge case
**Preconditions:** Goal 2000; enter 2.300 kcal today.
**Steps:**
1. Check `kcal_uebrig`.
**Expected:**
- State −300; `kcal_heute` attribute `remaining` −300.
**Automated:** none (manual only)

### NT-HA-007 — Sensors follow a change within seconds
**Priority:** P1   **Type:** Functional
**Preconditions:** Anna switched on.
**Steps:**
1. Enter food; change its amount; delete it; enter a weight; change the goal.
**Expected:**
- After each successful change the sensors update within a few seconds (the middleware wakes the loop), not after 10 minutes.
- A deleted entry lowers `kcal_heute` and `entries`; the entry of another day doesn't change today's sensors.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_the_middleware_wakes_the_sensors_after_a_change`, `nutrition_tracker/tests/test_sensors.py::test_a_change_publishes_soon_and_failures_are_retried`

### NT-HA-008 — Writes that change no sum don't publish
**Priority:** P3   **Type:** Functional
**Preconditions:** Anna switched on; note `last_updated` of the sensors.
**Steps:**
1. Create a product, change a recipe, toggle a favourite.
**Expected:**
- No new publish caused by these (sensor `last_updated` unchanged until the next periodic round).
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_writes_that_change_no_sum_leave_the_sensors_alone`

### NT-HA-009 — Offline entries reach the sensors after sync
**Priority:** P2   **Type:** Integration
**Preconditions:** Anna switched on; phone offline.
**Steps:**
1. Enter food offline; check the sensor; bring the phone online.
**Expected:**
- No change while offline; after the phone's sync the sensor updates within seconds.
**Automated:** none (manual only)

### NT-HA-010 — New day at midnight
**Priority:** P1   **Type:** Functional
**Preconditions:** Anna switched on with entries today; observe around midnight (or set the HA host clock).
**Steps:**
1. Watch the sensors from 23:58 to 00:02.
**Expected:**
- Within about a minute after midnight `kcal_heute`, `eiweiss_heute` etc. are 0, `entries` 0, `date` the new day, `last_reset` the new midnight; `kcal_uebrig` = goal.
- `gewicht` keeps the latest weight (not reset).
- "Today" is the add-on's local date: check that it matches HA's time zone (container TZ).
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_publishes_again_when_the_day_changes`

### NT-HA-011 — Long-term statistics behave over days
**Priority:** P3   **Type:** Integration
**Preconditions:** Sensors on for several days; History and Statistics graph card.
**Steps:**
1. Delete an entry during the day; look at the statistics of `kcal_heute` across days, and across a DST change night.
**Expected:**
- A drop during the day (deleted entry) is not treated as a new cycle (`state_class` total with `last_reset`); each day starts from 0 at local midnight, also on DST days (offset of `last_reset` is +01:00 or +02:00 accordingly).
**Automated:** partial: `nutrition_tracker/tests/test_sensors.py::test_daily_sums_keep_statistics_per_day`

### NT-HA-012 — Anna and Ben are isolated
**Priority:** P1   **Type:** Security
**Preconditions:** Anna switched on; Ben has entries (500 kcal) but did not switch on.
**Steps:**
1. Check States for any Ben sensor and Anna's values.
2. Ben switches on.
**Expected:**
- Step 1: no `sensor.ernaehrung_ben_*`; Anna's sensors contain only Anna's entries (370, not 870).
- Step 2: `sensor.ernaehrung_ben_kcal_heute` = 500 (key from his name, as no person entity is linked to his user); Anna's unchanged.
- Ben cannot switch Anna's sensors (the request always acts on the caller).
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_switching_on_publishes_the_day_of_that_person`

### NT-HA-013 — Unique keys for equal names
**Priority:** P2   **Type:** Edge case
**Preconditions:** Two HA users both with display name "Kim", no person entities linked.
**Steps:**
1. Both switch the sensors on (also try both at the same moment).
**Expected:**
- Keys "kim" and "kim_2"; entity ids `sensor.ernaehrung_kim_…` and `sensor.ernaehrung_kim_2_…`; no overwriting.
- Umlauts and special characters are made like HA would: "Jonas Müller" → `jonas_mueller`; a name of only emoji → key "person".
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_keys_stay_unique`, `nutrition_tracker/tests/test_sensors.py::test_slug_like_home_assistant`

### NT-HA-014 — Entity ids stay when the name changes
**Priority:** P2   **Type:** Regression
**Preconditions:** Anna switched on (key "jona").
**Steps:**
1. Rename Anna's HA user display name to "Annika"; open the tracker as her; wait for the next publish.
2. Switch off and on again.
**Expected:**
- Step 1: entity ids unchanged (`…_jona_…`); `friendly_name`/`person` change to "Annika" (and the MQTT device name to "Ernährung Annika").
- Step 2: the key is computed again (still "jona" while `person.jona` is linked).
**Automated:** none (manual only)

### NT-HA-015 — Switch off removes the sensors
**Priority:** P1   **Type:** Functional
**Preconditions:** Anna switched on.
**Steps:**
1. **Profil** → turn the switch off.
**Expected:**
- Toast "Sensoren entfernt"; the "Sensoren: …" line disappears.
- All six `sensor.ernaehrung_jona_*` states are removed within seconds (REST: deleted; Mosquitto: entities and the "Ernährung Anna" device disappear).
- They don't come back on later rounds or after an add-on restart.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_switching_off_deletes_the_sensors`

### NT-HA-016 — Switch off while HA can't be reached
**Priority:** P2   **Type:** Negative
**Preconditions:** Anna switched on. Restart HA Core and switch off during the restart.
**Steps:**
1. Switch off while Core is down; wait until it is up again.
**Expected:**
- The switch-off succeeds in the app; the delete is retried in the next round, so after HA is back the sensors are gone (not re-created).
**Automated:** partial: `nutrition_tracker/tests/test_sensors.py::test_a_change_publishes_soon_and_failures_are_retried`

### NT-HA-017 — Refused cases and the switch reverting
**Priority:** P2   **Type:** Negative
**Preconditions:** (a) local run without Supervisor; (b) inside HA without ingress user headers (person "Ich").
**Steps:**
1. `PUT api/sensors {"on": true}` in (a) and (b).
2. In the UI, make the request fail (DevTools offline) and toggle the switch.
**Expected:**
- (a): 400 "Sensoren gibt es nur, wenn das Add-on in Home Assistant läuft." (switching off still 200).
- (b): 400 "Ohne Home-Assistant-Benutzer gibt es keine Sensoren."
- Step 2: error toast ("Keine Verbindung zu Home Assistant"); the switch returns to its previous state and is enabled again.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_only_inside_home_assistant_and_for_ha_users`, `nutrition_tracker/tests/test_sensors.py::test_no_sensors_for_the_local_person`

### NT-HA-018 — Only reachable through ingress
**Priority:** P1   **Type:** Security
**Preconditions:** Inside HA; another container/host on the HA network.
**Steps:**
1. Call `PUT http://<addon-ip>:<port>/api/sensors` directly with forged `X-Remote-User-Id` headers.
**Expected:**
- 403 "Nur über Home Assistant erreichbar."; no sensors are switched for anyone.
**Automated:** none (manual only)

### NT-HA-019 — REST mode: back after an HA restart
**Priority:** P2   **Type:** Integration
**Preconditions:** REST (no Mosquitto). Anna switched on.
**Steps:**
1. Restart HA Core; watch States after it is up.
**Expected:**
- The sensors are missing at first and are back within about one minute (the loop checks every 60 s whether the first person's `kcal_heute` exists).
- In REST mode the entities have no unique id: they can't be renamed or put in an area in the UI.
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_publishes_again_when_home_assistant_lost_the_states`

### NT-HA-020 — Mosquitto: one device per person, kept across restarts
**Priority:** P2   **Type:** Integration
**Preconditions:** Mosquitto add-on + MQTT integration. Anna and Ben switched on.
**Steps:**
1. Settings → Devices: open "Ernährung Anna".
2. Rename an entity, assign the device to an area.
3. Restart HA Core.
**Expected:**
- Devices "Ernährung Anna" and "Ernährung Ben" (model "Home Assistant add-on"), each with six entities named "kcal heute", "kcal übrig", "Eiweiß heute", "Kohlenhydrate heute", "Fett heute", "Gewicht".
- Entity ids are the same as in REST mode (`sensor.ernaehrung_jona_kcal_heute`), unique ids `ernaehrung_jona_kcal_heute`.
- Renames and areas are kept; after the restart the entities are there immediately with their last values (retained messages).
**Automated:** `nutrition_tracker/tests/test_sensors.py::test_each_person_is_a_device`, `nutrition_tracker/tests/test_ha_states.py::test_an_entity_with_unique_id_device_and_its_old_entity_id`

### NT-HA-021 — Switching between REST and MQTT
**Priority:** P3   **Type:** Integration
**Preconditions:** Anna switched on in REST mode; automations use `sensor.ernaehrung_jona_kcal_heute`.
**Steps:**
1. Install and start Mosquitto (and the MQTT integration); wait up to 5 minutes.
2. Uninstall Mosquitto; wait up to 5 minutes.
**Expected:**
- Step 1: the add-on log says "sensors as MQTT entities (broker …)"; the old REST state is deleted first so the MQTT entity gets the same entity id (no `_2` suffix); automations keep working.
- Step 2: log "sensors through the REST API (no MQTT broker)"; sensors are posted as plain states again. Record whether stale MQTT entities remain (unavailable) in HA.
**Automated:** partial: `nutrition_tracker/tests/test_ha_states.py::test_mqtt_when_the_supervisor_names_a_broker_else_rest`

### NT-HA-022 — Gegessen? and backup restore update the sensors
**Priority:** P3   **Type:** Integration
**Preconditions:** Both add-ons; Anna switched on.
**Steps:**
1. Tap „Gegessen?“ in the Essensplaner as Anna.
2. **Profil** → **Sichern und wiederherstellen** → restore a file with today's entries.
**Expected:**
- After each, `kcal_heute` reflects the new entries within seconds.
**Automated:** none (manual only)

### NT-HA-023 — Import the blueprint
**Priority:** P2   **Type:** Integration
**Preconditions:** HA reachable via My Home Assistant.
**Steps:**
1. In DOCS.md ("In Home Assistant") tap **Blueprint übernehmen**, or Settings → Blueprints → Import with the `source_url`.
**Expected:**
- Blueprint "Ernährungstagebuch: Ans Eintragen erinnern" (domain automation) imports without errors.
- Inputs: "Sensor „kcal heute“" (entity, domain sensor), "Handy" (mobile_app device), "Uhrzeit" default 20:00:00, "Weniger als" default 800 kcal (0–5000, step 50).
**Automated:** partial: `nutrition_tracker/tests/test_blueprints.py::test_blueprint_is_complete`

### NT-HA-024 — Reminder when little was entered
**Priority:** P1   **Type:** Integration
**Preconditions:** Anna's sensors on; automation from the blueprint with her `kcal_heute`, her phone, time a few minutes ahead, threshold 800. Today 450 kcal entered.
**Steps:**
1. Wait for the time.
**Expected:**
- Notification on the phone, title "Ernährungstagebuch", text "Heute erst 450 kcal eingetragen. Fehlt noch etwas?"
**Automated:** partial: `nutrition_tracker/tests/test_blueprints.py::test_blueprint_names_the_sensor_the_add_on_makes`

### NT-HA-025 — Nothing entered today
**Priority:** P2   **Type:** Edge case
**Preconditions:** As NT-BP-002 with no entries today (sensor 0).
**Steps:**
1. Wait for the time.
**Expected:**
- Notification "Heute noch nichts eingetragen. Fehlt noch etwas?"
**Automated:** none (manual only)

### NT-HA-026 — No reminder at or above the threshold
**Priority:** P2   **Type:** Negative
**Preconditions:** Threshold 800.
**Steps:**
1. Run once with exactly 800 kcal today, once with 1.200.
**Expected:**
- No notification in both cases (condition is strictly below).
**Automated:** none (manual only)

### NT-HA-027 — Sensor unknown or missing at reminder time
**Priority:** P3   **Type:** Edge case
**Preconditions:** Automation set up; then (a) Anna switches the sensors off, (b) REST mode and HA restarted less than a minute before the time.
**Steps:**
1. Wait for the time.
**Expected:**
- No notification and no automation error spam (numeric_state condition fails on a missing/unknown state); record the trace message. Note for users: switching sensors off silently disables the reminder.
**Automated:** none (manual only)

### NT-HA-028 — Reminder for two persons
**Priority:** P3   **Type:** Integration
**Preconditions:** Anna and Ben both switched on; two automations from the blueprint, each with own sensor and phone.
**Steps:**
1. Anna enters 1.500 kcal, Ben 300 kcal; wait for the time.
**Expected:**
- Only Ben's phone gets "Heute erst 300 kcal eingetragen. Fehlt noch etwas?"; Anna gets nothing.
**Automated:** none (manual only)
