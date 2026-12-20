# 0054: Log level option, cookie file in the add-on's config folder, sensor statistics, store presentation

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0013](0013-instagram-login.md) (Instagram login), [0043](0043-tracker-ha-sensors.md) (the tracker's sensors), [0046](0046-ha-fit.md) (the first HA fit batch), the review of 2026-12-20 (HA-4 in part, HA-6, HA-7, HA-8)

## Context

The review's HA findings that are left:

- **HA-6, logging:** there is no `log_level` option, the usual add-on convention. Uvicorn writes a line for every request, polls included, which fills the add-on log.
- **HA-7, the cookie file:** it lives in the shared `/share` folder. The current convention is `map: addon_config`: a folder per add-on (`/addon_configs/<slug>/` on the host, `/config` in the container) that is part of that add-on's backup. The planner's required API key was not explained.
- **HA-4, statistics:** the tracker's daily sums (kcal, protein, carbs, fat today) were `state_class: measurement`. HA's long-term statistics then average them instead of treating them as a sum that starts again each day. The main part of HA-4 is real entities with a `unique_id`, through MQTT discovery. It needs a broker (the Mosquitto add-on) and changes how the sensors reach HA, so it gets its own batch.
- **HA-8, store presentation:** `repository.yaml` names no contact, and the README has no button to add the repository.

HA-2 (the HA base image, AppArmor, prebuilt images) changes the image and its lock files. It gets its own batch too.

## Decision

- **`log_level`** (`debug|info|warning|error`, default `info`) in both add-ons:
  - `config.setup_logging()` sets the root level when the app is imported. Uvicorn has set up its loggers by then.
  - `uvicorn.access` logs only at `debug`.
- **The cookie file:**
  - The Essensplaner maps `addon_config` (read-only).
  - Without the `instagram_cookies` option, `/config/instagram_cookies.txt` is used if it exists.
  - `share:ro` stays, so existing setups with a path under `/share` keep working.
- **DOCS.md** says the Essensplaner's API key is required for imports, while the planner and the shopping list work without it.
- **The tracker's daily sums** are `state_class: total` with `last_reset` at local midnight of their day. "kcal übrig" and the weight stay `measurement`.
- **Store presentation:** `repository.yaml` names the issue tracker as contact. The README has the "Add repository" button (`my.home-assistant.io`).

## Consequences

- The add-on log shows the add-on's own lines. With `debug`, it also lists every request again.
- The cookie file can now be kept in the add-on's own folder, where it is backed up with the add-on. Old paths still work.
- With `total`, a deleted entry lowers the day's sum without being counted as a new day. HA's statistics give one sum per day.
- Still open: real entities (HA-4, MQTT discovery) and the base image with AppArmor (HA-2).
