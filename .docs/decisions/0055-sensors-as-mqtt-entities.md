# 0055: Sensors as MQTT entities when the Mosquitto add-on is there

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0031](0031-plan-sensors.md) (plan sensors), [0043](0043-tracker-ha-sensors.md) (the tracker's sensors), [0046](0046-ha-fit.md) (sensors back within a minute), [0047](0047-locked-dependencies.md) (locked dependencies), [0049](0049-module-split-and-shared-files.md) (shared files), [0054](0054-log-level-addon-config-statistics.md) (daily sums as totals), the review of 2026-12-20 (HA-4)

## Context

Both add-ons set their sensors through HA's REST API (`POST /api/states/...`):

- the Essensplaner: `sensor.essensplaner_heute` and `_morgen`;
- the tracker: six sensors per person who switches them on.

Such states are not entities:

- **No `unique_id`:** HA says the entity can't be managed, so it can't be renamed, put in an area or hidden, and it has no device.
- **Gone after an HA restart:** since 0046 they are back within a minute. An automation that runs right after the restart can still miss them.

A custom integration would need a second install step. MQTT discovery is the usual way for add-ons: an add-on asks the Supervisor for the broker (`services: mqtt:want`) and publishes retained configs. Many installations run the Mosquitto add-on, but not all.

## Decision

**One new shared module, `app/ha_states.py`.** It is the same file in both add-ons, listed in `tests/test_shared.py`, with shared tests in `tests/test_ha_states.py`.

- **`States(token, node)`** chooses the way and asks the Supervisor again every 5 minutes:
  - **MQTT** when the Supervisor names a broker (`GET /services/mqtt`);
  - **REST** otherwise, as before;
  - if the Supervisor doesn't answer, the way chosen before stays.

  Every way has `post`, `delete`, `exists` and `batch`.
- **`MqttStates`** publishes three retained messages per sensor:
  - the discovery config under `homeassistant/sensor/<node>/<object id>/config`;
  - the state as JSON (`value_template`, `null` shows as unknown, and `last_reset` for the daily sums);
  - the other attributes (`json_attributes_topic`).

  The config has:
  - the `unique_id` (the object id, e.g. `essensplaner_heute`);
  - the `default_entity_id`: the entity id the REST API used, so automations and blueprints keep working;
  - unit, icon, `state_class`, `device_class`;
  - a device: "Essensplaner" in the planner, and "Ernährung <name>" per person in the tracker.

  The config is sent again only when it changes, or after a failed send. Before an entity's first config, its plain state is deleted, so HA doesn't give the new entity another id.
- **Deleting** (a person switches the sensors off) sends empty retained messages. HA then removes the entity, and the broker forgets it.
- **One connection per round:** `batch()` collects the messages of a publish round. They go out together through `paho.mqtt.publish.multiple`, with QoS 1 and the broker's login.
  - `paho-mqtt` is a new direct dependency in both add-ons, pinned and locked with hashes (0047).
  - paho logs a spurious error line after its own clean disconnect; that line is filtered out.
- **The loops stay as they are** (publish after changes, at midnight and every 10 minutes). With MQTT, `exists` is always true, so the restart check doesn't post again: the broker keeps the values.

## Consequences

- With Mosquitto, the sensors are manageable entities with devices and survive HA's restarts. Without it, nothing changes.
- **Moving to MQTT:** an installation picks up a newly installed Mosquitto within 5 minutes. The entity ids stay.
- **Removing Mosquitto:** the add-on falls back to plain states. The MQTT entities stay in HA's registry until removed there.
- **Requires** HA with `default_entity_id` in MQTT discovery (2025.10 or later), and the MQTT integration set up for the broker.
- **Checked:** against a real Mosquitto 2.1 in Docker, the config, state and attributes are retained, and a delete clears them. Not checked yet against a real HA.
