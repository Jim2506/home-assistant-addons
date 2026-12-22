# BUG-032 — Decision 0043 still states `measurement` and a 10-minute return after an HA restart

- **Add-on:** Ernährungstagebuch
- **Kind:** decision record outdated
- **Severity:** low
- **Status:** open (confirmed); the content is already superseded by 0046 and 0054, only the pointer in 0043 is missing
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-HA-004, NT-HA-019 (in .tests/ernaehrungstagebuch/11-ha-sensors-and-blueprints.md)

## The doc says
`.docs/decisions/0043-tracker-ha-sensors.md` (Status: „accepted“):

- line 22: „All have `unit_of_measurement`, `state_class: measurement` (so HA keeps statistics), …“
- line 28: „… disappear on an HA restart until the next round (at the latest after 10 minutes).“

`nutrition_tracker/DOCS.md` (section on the sensors) matches the code: „Ohne Mosquitto fehlen sie nach einem Neustart von Home Assistant höchstens eine Minute.“

## The code does
- `nutrition_tracker/app/ha_sensors.py:81-82`: `if suffix in DAILY_SUMS:  # sums that start again each day …` → `attributes |= {"state_class": "total", "last_reset": day_start}`; only „kcal übrig“ and the weight stay `measurement` (`:80`).
- `shared/app/ha_states.py:199`: `CHECK_S = 60  # how often HA is asked whether the sensors are still there (gone after its restart)`.

These were decided later: [0046](../.docs/decisions/0046-ha-fit.md) (check every minute, back within a minute) and [0054](../.docs/decisions/0054-log-level-addon-config-statistics.md) (daily sums as `total` with `last_reset`); [0055](../.docs/decisions/0055-sensors-as-mqtt-entities.md) adds MQTT entities that survive the restart. 0043 doesn't point to any of them.

## Fix idea
Don't rewrite 0043's body. Follow the repository's convention for partly superseded decisions and only extend its Status line, e.g.:

> - **Status:** accepted; the restart gap superseded by [0046](0046-ha-fit.md) (back within a minute), the daily sums' `state_class` by [0054](0054-log-level-addon-config-statistics.md) (`total` with `last_reset`), the plain states by [0055](0055-sensors-as-mqtt-entities.md) (MQTT entities with Mosquitto)

No new decision is needed (the superseding ones exist). Developer docs only: no version bump, no CHANGELOG entry.
