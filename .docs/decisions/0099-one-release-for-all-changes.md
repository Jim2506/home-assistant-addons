# 0099: One release for all changes since the last one, made by `/release`

- **Status:** accepted
- **Date:** 2026-12-30
- **Amends:** [0088](0088-feature-workflow.md) and [0097](0097-own-worktree-per-session.md): features and `/bugfix` runs no longer bump versions or write CHANGELOG sections
- **Context of:** [0070](0070-batch-api-and-prebuilt-images.md) (a version is published once, on a push to `main`)

## Context

Every feature and every `/bugfix` run made its own release: a version bump and a CHANGELOG section on its branch. On 2026-12-28 alone the Ernährungstagebuch went from 0.15.7 to 0.18.1, for changes that reached Home Assistant together. Most of those versions served nobody, parallel branches collided in `config.yaml` and `CHANGELOG.md` at every merge, and the CHANGELOG didn't tell new features from fixes.

## Decision

- **Only the `/release` skill changes `version` and `CHANGELOG.md`.** Features and fixes land on `main` without them. The user decides when to release.
- **One release holds everything since the last published version**, with one bump per changed add-on: minor if it has at least one feature, else patch. Published means pushed to `origin/main`; a version that exists only locally is folded into the next release.
- **The CHANGELOG section is split into `### Features` and `### Fixes`.** Polish and internal changes go under Fixes. Sections written before this decision stay as they are.
- **The text is written with the change**, as lines in the commit message: `Changelog-Feature(<add-on>): …` and `Changelog-Fix(<add-on>): …`, with `meal_planner`, `nutrition_tracker` or `both`. `/release` collects them from the git log and checks them against the diff, so a forgotten line is noticed.
- A fixed bug is `fixed, unreleased (<add-on>)` in `.bugs/` until `/release` writes the version.

Considered and not taken: an "Unreleased" section in `CHANGELOG.md` (parallel branches would still collide in it, and Home Assistant shows the file from `main`, so users would read about changes they can't install), and one file per change in a folder (no collisions, but one more place to maintain and clean up; the commit message does the same).

## Consequences

- Parallel branches no longer conflict in versions and CHANGELOGs.
- A merged change doesn't reach Home Assistant until a `/release` is made and pushed.
- `main` can be pushed between releases: the publish workflow skips a version that exists. But Home Assistant reads `config.yaml`, `DOCS.md` and the translations from `main` directly, so a new add-on option or permission would show up there before its image does. When such a change is waiting, push only after the release.
