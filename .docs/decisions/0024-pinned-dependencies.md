# 0024: Pin direct dependencies, except yt-dlp

- **Status:** accepted; its last point (no lock file) superseded by [0047](0047-locked-dependencies.md)
- **Date:** 2026-12-18

## Context

`requirements.txt` listed package names only. HA builds the image on the user's machine, so every rebuild (each add-on update) installed whatever was newest that day; a breaking release of FastAPI, Pydantic or the Anthropic SDK could break the add-on without any change in this repository, and CI tested other versions than the user got.

## Decision

- **Direct dependencies are pinned** with `==` in `requirements.txt` and `requirements-dev.txt`, at the versions the tests pass with.
- **yt-dlp stays unpinned**: old versions stop working with Instagram; it is also upgraded at runtime ([0021](0021-ytdlp-self-update.md)).
- **Dependabot** (`.github/dependabot.yml`) opens a weekly pull request with updates (pip, grouped; GitHub Actions); CI runs the offline and browser tests on it. Merging it plus a version bump ships the update.
- Transitive dependencies are not locked: a full lock file would have to be generated for the image's platform (Linux, Python 3.12, amd64/aarch64) and adds tooling for a small add-on.

## Consequences

- Rebuilds are reproducible for the direct dependencies; a transitive dependency can still change.
- Updates need a merge; security fixes arrive through Dependabot's pull requests.
