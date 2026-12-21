# 0069: Alpine fixes at build time, no tempio, pip's SBOM not scanned

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0056](0056-ha-base-image-and-apparmor.md) (HA's base image), [0061](0061-repository-upkeep.md) (pinned base image, image scan)

## Context

The weekly Trivy scan of both images failed with 52 HIGH findings, none from our own dependencies:

- **Alpine packages** (busybox, OpenSSL, libxml2, SQLite, krb5): the base image is pinned to a release (0061), `3.14-alpine3.24-2026.11.1`, the newest of its line; Alpine has fixed them since.
- **`/usr/bin/tempio`**, HA's Go templating tool for add-on start scripts, built with old Go libraries. Neither add-on uses it (the CMD starts uvicorn directly; there are no s6 or bashio scripts), and nothing in the base image calls it.
- **setuptools 70.3.0**, a false positive: it is not installed. pip ships an SBOM (`pip/_vendor/bom.cdx.json`) that lists the tools pip was built with, and Trivy reads it as installed packages.

## Decision

- Both Dockerfiles run `apk upgrade --no-cache` before installing anything, so a build gets Alpine's fixes released since the pinned base image. The pin still decides Python, Alpine's branch and s6.
- They remove `/usr/bin/tempio`.
- The Trivy step skips pip's SBOM file (`--skip-files`), so only installed packages count.

## Consequences

- Two builds of the same commit can differ in Alpine patch releases. Only fixes within the pinned Alpine branch come in, so we accept that.
- If an add-on ever needs `tempio` (start scripts that render templates), the line removing it goes, and its findings then need a newer base image.
- A newer base image release is still reported by `tools/check_base_image.py` and should still be adopted; the upgrade covers only the time in between.
