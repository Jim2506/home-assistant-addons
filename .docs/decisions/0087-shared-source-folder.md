# 0087: One source folder for the shared files, copied by a sync tool

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0049](0049-module-split-and-shared-files.md) (module split, shared files), [0076](0076-shared-ui-and-recipe-editor.md) (shared UI), [0084](0084-code-health.md) (more shared backend files); review [2026-12-22](../../.review/2026-12-22-review.md) ARCH-2

## Context

- **The shared files were copied by hand (ARCH-2).** 20 files under `app/` and 9 tests are the same in both add-ons. A change was made in one add-on and copied to the other; `tests/test_shared.py` kept a hand-written list of them and failed when the copies differed.
- **Nothing said which copy was right.** When the copies differed, the test could only say that they did; which one held the newer change had to be worked out from the diff.
- **The list drifted.** `CLAUDE.md` and the test listed the files separately; a new shared file had to be added in both.
- **Each add-on must still build from its own folder.** HA builds an add-on from its folder alone and the Dockerfiles copy only `app/`, so the add-ons cannot import from a folder next to them.

## Decision

- **`shared/` at the repository root is the one source.** Its paths mirror an add-on folder: `shared/app/claude.py` is `<add-on>/app/claude.py`, `shared/app/static/js/ui.js` is `<add-on>/app/static/js/ui.js`, `shared/tests/test_db.py` is `<add-on>/tests/test_db.py`. A file is shared because it is in `shared/`; there is no other list.
- **The copies stay committed in both add-ons.** Builds, the HA add-on store and the tests of one add-on see a complete folder, as before.
- **`tools/sync_shared.py` copies `shared/` into both add-ons.** Python, so it runs on Windows and in CI. It writes only files that differ, so a second run changes nothing.
  - `--check` only reports copies that differ (exit 1); CI's lint job runs it.
  - It refuses to overwrite a copy that differs and was changed after its source file, which is most likely an edit made in the add-on by mistake: `--from <add-on>` takes that add-on's differing copies into `shared/` first, `--force` overwrites.
  - It does not delete: a file taken out of `shared/` is deleted from both add-ons by hand.
- **`tests/test_shared.py` takes its list from `shared/`** and checks both add-ons' copies against it, so either add-on's suite fails when any copy differs. It is itself in `shared/`, and finds `shared/` two folders above its own (the repository root, whether it runs as `shared/tests/` or `<add-on>/tests/`). A test that `shared/` is there and holds the test keeps it from passing with nothing to compare.
- **Line ends are ignored when comparing** (both in the tool and the test), as before: checkouts on Windows may convert them.

## Consequences

- A shared file is edited in one place and synced with one command; the add-ons' copies are only written by the tool.
- Adding a shared file means putting it into `shared/` and syncing; the test and the tool pick it up.
- The repository holds a third copy of each shared file. The add-on copies are still what ships; `shared/` is not part of any image.
- A change to a shared file under `app/` still bumps both add-ons' versions (HA rebuilds only on a new version); a change to a shared test does not.
- An edit made in an add-on's copy is still caught: by `test_shared.py`, by `--check` in CI, and by the sync tool's refusal to overwrite it.
