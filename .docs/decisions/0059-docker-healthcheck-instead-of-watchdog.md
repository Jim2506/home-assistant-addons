# 0059: Docker's health check instead of config.yaml's watchdog

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0046](0046-ha-fit.md) (the watchdog on `api/health`), [0056](0056-ha-base-image-and-apparmor.md) (HA's base image)

## Context

A newer version of the add-on linter (`frenck/action-addon-linter@v2`, the store's rules) fails CI with two errors:

- `watchdog` in `config.yaml` is obsolete; HA wants the image's own Docker `HEALTHCHECK`.
- `ingress_port: 8099` in the Essensplaner is HA's default and must be left out.

## Decision

- **Health check:**
  - `watchdog:` goes from both `config.yaml`s.
  - Each Dockerfile gets a `HEALTHCHECK` that calls `http://127.0.0.1:<port>/api/health` with Python's `urllib` (Python is in the image; no extra package). It runs every 30 s with a 60 s start period and 3 retries.
  - With the add-on's watchdog switched on in HA, the Supervisor restarts an unhealthy container.
  - `api/health` stays the one path admitted from any address (0046), so the check works with `SUPERVISOR_TOKEN` set.
- **Port:** the Essensplaner leaves `ingress_port` out and uses the default 8099. The Ernährungstagebuch keeps `ingress_port: 8100`.
- **Tests:** `tests/test_addon.py` checks that `watchdog` is gone and that the Dockerfile has the health check on the add-on's port. It also checks that the Essensplaner has no `ingress_port` and listens on 8099.

## Consequences

- `docker ps` and `docker inspect` show the add-on as healthy or unhealthy, outside HA too.
- If HA changes the default ingress port, the Essensplaner's Dockerfile must follow; the test pins 8099.
