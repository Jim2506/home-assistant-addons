# 0056: Home Assistant's base image and an AppArmor profile

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0046](0046-ha-fit.md) (the first HA fit batch; `init` left at its default), [0047](0047-locked-dependencies.md) (locked dependencies), the review of 2026-12-20 (HA-2)

## Context

Both add-ons were built `FROM python:3.12-slim`:

- No HA base image, no `build.yaml`, no `io.hass.*` labels.
- No AppArmor profile, so HA's security rating misses that point.

HA's own add-ons build on `ghcr.io/home-assistant/{arch}-base-python`. That image is Alpine with s6-overlay as its init, and it has tags per Python and Alpine version. The current tags start at Python 3.13; there is no 3.12 tag on a current Alpine.

## Decision

- **Image:**
  - `build.yaml` names `ghcr.io/home-assistant/{arch}-base-python:3.14-alpine3.24` for amd64 and aarch64.
  - The Dockerfile has `ARG BUILD_FROM` with the amd64 image as default, so plain `docker build` works in CI and locally.
  - It sets the `io.hass.type/name/arch/version` labels.
- **Init:**
  - `init: false`: s6-overlay's `/init` is the image's entrypoint and must be PID 1.
  - It runs uvicorn as the image's command and stops it with the container (3–4 s).
- **Python 3.14**, as in HA itself:
  - `tools/lock-requirements.sh` locks inside the base image (without its init), so markers fit.
  - The lock files changed only in comments. No pin moved.
  - CI and the weekly audit run on Python 3.14.
- **Wheels:** every locked package installs from a musl wheel except `jstyleson`, a 2 kB pure-Python sdist. No compiler is needed, also not on a Raspberry Pi. yt-dlp's update at runtime works as before.
- **AppArmor:** `apparmor.txt` per add-on, a profile named after the slug.
  - **Allowed:** all files (the app writes `/data`, pictures, and the planner's yt-dlp update writes site-packages) and IPv4/IPv6/Unix/netlink sockets.
  - **Capabilities:** the few that s6-overlay needs (chown, dac_override, fowner, fsetid, kill, setuid, setgid, sys_resource).
  - **Signals:** within the profile, and from outside (stopping).
  - **Denied:** mount, umount, pivot_root, ptrace, writes to `/proc/sys/kernel` and `/sys`, and `/proc/kcore`.
  - `apparmor_parser` accepts both profiles. Docker Desktop doesn't enforce AppArmor, so whether HA runs the add-on under it is checked on a real HA after the update.
- **Not done:**
  - **Prebuilt images:** they need a release workflow that pushes multi-arch images to GHCR, and `image:` in `config.yaml`. That stays in the backlog.
  - **Running as non-root:** `/data` belongs to root, and the yt-dlp update writes to site-packages.

## Consequences

- The add-on store shows the AppArmor point and the standard labels. HA builds on its own base image.
- **If HA refuses to start the add-on under the profile**, the add-on log names the denied access. The profile can then be widened, or the file removed: without it, HA runs the add-on unconfined as before.
- **Image size:** 237 MB for the Essensplaner (Alpine plus s6). Updates still build on the device until prebuilt images exist.
- **The base image tag is pinned:** moving to a newer Python or Alpine is a change to `build.yaml`, the Dockerfile default and the lock script. `tests/test_addon.py` checks that they agree.
