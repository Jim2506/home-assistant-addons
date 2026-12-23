# 0043: Tracker phase 6: sensors per person, reminder blueprint

- **Status:** accepted; the gap after an HA restart superseded by [0046](0046-ha-fit.md) (back within a minute), the daily sums' `state_class` by [0054](0054-log-level-addon-config-statistics.md) (`total` with `last_reset`), the plain states by [0055](0055-sensors-as-mqtt-entities.md) (MQTT entities with Mosquitto)
- **Date:** 2026-12-20
- **Context of:** [0031](0031-plan-sensors.md) (the Essensplaner's plan sensors), [0032](0032-timers-to-taste-blueprints.md) (blueprints), phase 6 of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- Dashboards and automations should see a person's day: kcal and macros eaten, kcal left, the latest weight. One use is an evening reminder when little was entered.
- The diary is private per person (0038), but HA states can be read by every HA user of the installation (dashboards, history, developer tools). Publishing everyone's diary as sensors would break that privacy.

## Decision

- **Opt-in per person:** Profil → "In Home Assistant" → **Meine Werte als Sensoren**, off by default. Only shown inside HA (with `SUPERVISOR_TOKEN`) and for an identified HA user. The note says that every user of this Home Assistant can see the sensors. New table `ha_sensors(person_id, key)`; `PUT api/sensors {on}`.
- **Entity ids:** `sensor.ernaehrung_<key>_…`. The key is fixed when the person switches the sensors on: it is the object id of the HA person entity whose `user_id` is the person (`person.jona` → `jona`), else the person's name as a slug. A number is added if the key is taken. Entity ids then don't change when a name changes.
- **Six sensors per person**, written through HA's REST API (`homeassistant_api: true`, `POST /api/states/...`) as in 0031:
  - `kcal_heute`: kcal today, with attributes `goal`, `remaining` and `entries`.
  - `kcal_uebrig`: goal minus eaten, `unknown` without a goal.
  - `eiweiss_heute`, `kohlenhydrate_heute`, `fett_heute`: grams today.
  - `gewicht`: the latest weight in kg, with attributes `measured` (its day) and `bmi`.

  All have `unit_of_measurement`, `state_class: measurement` (so HA keeps statistics), `friendly_name` ("Ernährung Jona kcal heute"), `date` and `person`. "Today" is the add-on's local date.
- **When:** at start, after every successful change request to the API (the middleware wakes the loop), and every 10 minutes, which also starts the new day after midnight. Switching off deletes the six states (`DELETE /api/states/...`); a failed delete is retried in the next round.
- **Blueprint** `blueprints/automation/ernaehrungstagebuch/eintragen.yaml`, "Ans Eintragen erinnern". At a chosen time (default 20:00), if the chosen `kcal_heute` sensor is below a threshold (default 800 kcal), it notifies a mobile_app device: "Heute erst 640 kcal eingetragen. Fehlt noch etwas?". Imported by URL like the Essensplaner's (0032). The Essensplaner's blueprint tests now cover only its own folder; the tracker tests its blueprint.

## Consequences

- As with 0031, the sensors are plain states, not registered entities. They have no unique id, can't be renamed in the UI, and disappear on an HA restart until the next round (at the latest after 10 minutes).
- Entries made offline (0041) reach the sensors when the phone has synced.
- An HA administrator could always read the database; with the sensors on, every HA user can see the day's sums, but still not the diary itself.
- The blueprint needs the person to have switched the sensors on, and the sensor chosen by hand.
