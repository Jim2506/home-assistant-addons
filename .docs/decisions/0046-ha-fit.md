# 0046: HA fit: sensors back after a restart, watchdog, cold backups, store metadata

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0031](0031-plan-sensors.md) (plan sensors), [0043](0043-tracker-ha-sensors.md) (tracker sensors), [0044](0044-security-boundaries.md) (ingress only), [0045](0045-data-integrity.md) (WAL left open), the review of 2026-12-20 (HA-1, HA-3, HA-4, HA-5, HA-8, HA-9, NT-4, NT-5, TEST-6)

## Context

The review of 2026-12-20 found places where the add-ons don't fit Home Assistant as well as they could:

- **`init: false`** made uvicorn PID 1 in the container. Nothing reaped the child processes of yt-dlp and pip, and signals reached no init.
- **Sensors after an HA restart:** states set over the REST API are not stored by HA. They were missing until the next publish, up to ten minutes later. They also kept yesterday's day until then after midnight.
- **The wake-up after a change** set an `asyncio.Event` from the worker threads of the endpoints. `asyncio.Event` isn't thread-safe, so a change could fail to wake the loop.
- **No watchdog:** an add-on that hung while its process kept running stayed hung.
- **Backups of a running SQLite file:** HA copies `/data` while the add-on runs, so a backup could hold a database in the middle of a write.
- **Store metadata:** no icon or logo, no English option labels, no `url`.
- **CI:** nothing checked `config.yaml` the way the add-on store does, or that the image builds and starts. No test pinned the Essensplaner's slug (the tracker's was pinned).

## Decision

- **Default init:** `init: false` is removed. The Supervisor's default runs Docker's init as PID 1, which reaps child processes and forwards signals.
- **Sensor loop checks every minute** (`CHECK_S = 60`). Each round, the loop publishes if one of these holds:
  - a change woke it;
  - it has not published yet;
  - the last publish failed;
  - the day changed;
  - `PUBLISH_S` (ten minutes) passed;
  - HA no longer has the first sensor (`GET /api/states/<id>` answers 404, so HA restarted).

  The check is one small request a minute. The tracker also publishes when sensors of a person who switched them off are still to be deleted.
- **Thread-safe wake:** `changed()` sets the event through `loop.call_soon_threadsafe` once the loop runs. Before that, it sets the event directly (tests, startup).
- **Watchdog:**
  - `watchdog: "http://[HOST]:[PORT:…]/api/health"` in both `config.yaml`.
  - `GET /api/health` answers `{"ok": true}` after a `SELECT 1`, so a broken database also counts as down.
  - `link.py` admits this one path from any address inside HA, because the Supervisor's probe doesn't come through ingress. It reveals nothing.
- **Cold backups:** `backup: cold`. HA stops the add-on while it backs up `/data` and starts it again afterwards, so the SQLite file is always copied whole. WAL mode (left open in 0045) isn't needed for consistent backups, and it stays off.
- **Store metadata:** `icon.png` (128×128) and `logo.png` (250×100), drawn from the panel's MDI glyph. `translations/en.yaml` mirrors `de.yaml`. `url` points to the repository.
- **CI:** a third job per add-on runs `frenck/action-addon-linter`, builds the image with `docker build` and checks that the image starts and answers `/api/health`.
- **Tests:**
  - the sensor loops: restart, midnight, retry after a failure, wake from a worker thread;
  - `/api/health` from outside ingress;
  - the `config.yaml` keys, matching option keys in `en.yaml` and `de.yaml`, and PNG icons;
  - a pin of `slug: meal_planner`.

## Consequences

- During an HA backup, both add-ons are stopped for a few seconds: the app doesn't answer, and the sensors aren't updated. They start again by themselves. A shopping-list check made offline in that time is sent afterwards, as usual.
- After an HA restart, the sensors are back within a minute instead of ten.
- The sensor loops make one extra request to HA a minute.
- A hung add-on is restarted by the Supervisor. With the watchdog, a database that can't be opened shows as restarts in the log.
- Not done (the review's long-term items): sensors as real entities via MQTT (backlog), the HA base image, AppArmor and prebuilt images.
