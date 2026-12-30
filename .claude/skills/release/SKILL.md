---
name: release
description: Makes one release of everything that changed since the last published version - collects the merged features and fixes per add-on, bumps each changed add-on's version once (minor with a feature, else patch), writes one CHANGELOG section split into Features and Fixes, marks the fixed bugs with the version, and fast-forwards main. The only place versions and CHANGELOGs change. Never pushes. Use when the user asks for a release or a version bump, or types /release. Args, none = release; "plan" = show the versions and the CHANGELOG draft only, change nothing.
---

# Release

Features and fixes land on `main` **without** a version bump or a CHANGELOG entry. This skill collects them and makes **one release per changed add-on** ([0099](../../../.docs/decisions/0099-one-release-for-all-changes.md)). A push to `main` publishes it, and pushing is up to the user: **never push.**

It works in its own worktree `../home-assistant-addon-meal-release-<date>` on `release/<date>` ("Parallel sessions" in CLAUDE.md), never in the main checkout, apart from the fast-forward at the end. With `plan`, do steps 1 to 3 by reading `main` (`git show main:<path>`) and stop: no worktree, no branch, no file.

## 1. Find the last release

`git fetch origin`, then per add-on (`meal_planner`, `nutrition_tracker`):

```sh
git log --first-parent -1 --format=%H -G'^version:' origin/main -- <add-on>/config.yaml   # <base>: the last published release
git show origin/main:<add-on>/config.yaml | grep '^version:'                              # <old>: its version
```

**Published means pushed.** A version that is only on the local `main` was never published: its changes belong to this release, and its CHANGELOG section is folded into the new one (step 4). If `origin` can't be reached, say so and use the `origin/main` that is there. If `origin/main` has commits that `main` lacks, stop and tell the user: `main` has to be brought up to date first.

Then the worktree: `git worktree add -b release/<date> ../home-assistant-addon-meal-release-<date> main` (date as `YYYY-MM-DD`; a second one the same day adds `-2`). If a release branch is left from an unfinished run, ask whether to continue it.

## 2. Collect the changes

Per add-on:

```sh
git log --no-merges --format='%n== %h %s%n%b' <base>..main     # every commit, with its Changelog lines
git diff --stat <base> main -- <add-on>                        # what really changed
```

**Is there anything to release?** An add-on is released if a shipped file changed: anything in its folder except `tests/`, `CHANGELOG.md`, `pytest.ini`, `requirements*.in`, `requirements-dev.txt` and `requirements-ui.txt`. (Shared files are copied into both folders, so the diff shows them.) An add-on without such a change gets no bump. If neither has one, say so, remove the worktree and stop.

**The entries** come from the lines in the commit messages:

```
Changelog-Feature(<meal_planner|nutrition_tracker|both>): <text>
Changelog-Fix(<meal_planner|nutrition_tracker|both>): <text>
```

Check them against the diff, since the lines can be missing or out of date:

- **A shipped change without a line** (dependency updates, a merge by hand, work from before this skill): write the entry from the commit, its diff, and its `.features/NNNN-slug/` folder or `.bugs/` file. Every commit that changes a shipped file ends up in an entry or is left out for a reason you can name.
- **A line whose change is gone** (reverted, or replaced by a later commit) is dropped. Several lines on the same thing become one entry that describes the final state.
- **A fix of something that was never published** (a bug in a feature of this same release) is not an entry: users never had the bug.

## 3. Version and draft

- **Version:** one bump from `<old>`, however many changes there are. At least one feature: minor (0.43.2 → 0.44.0). Otherwise: patch (0.43.2 → 0.43.3). Each add-on on its own.
- **CHANGELOG section**, at the top of the add-on's `CHANGELOG.md`:

```markdown
## 0.44.0

### Features

- <new or changed behaviour the user can notice as something new>

### Fixes

- <what was wrong and works now>
- Internal: <dependency updates, refactoring; one line for all of them>
```

Only these two headings, in this order; leave out an empty one. Polish and internal changes go under Fixes, the internal line last. Most important entry first. The text is English and written for users, with German UI labels as they appear in the app („…“), without commit, bug or feature numbers. Say what changes in that add-on: a `both` line may need different wording in each. Don't rearrange the sections of published versions.

With `plan`, show the drafts and the versions, and stop here.

## 4. Write it

In the release worktree:

1. `version` in `config.yaml` and the CHANGELOG section of each released add-on. Remove the sections of versions that were never published, once their entries are in the new one.
2. **Bugs:** in `.bugs/`, every status `fixed, unreleased (<add-on>)` becomes `fixed in <add-on> <version>` (`fixed in both Essensplaner <x> / Ernährungstagebuch <y>`), and `unreleased` in the Version column of the "Fixed" table in `.bugs/README.md` becomes the same version. Also correct bug files that name a version folded in step 1. Find them with `grep -rn "unreleased" .bugs/`.
3. Check: `python -m pytest -q` in both add-ons (`test_addon.py` compares version and CHANGELOG), `python -m pytest -q -m ui` in each released add-on whose `app/static/` changed since its base, and from the root `ruff check .` and `python tools/sync_shared.py --check`. If something fails, don't release: show the user, file the bug in `.bugs/`, and leave the fix to `/bugfix`.
4. One commit: `Release Essensplaner <x>, Ernährungstagebuch <y>` (only the released ones), with the attribution line.

## 5. Land on `main`

- If `main` moved since step 1, `git merge main` into the release branch, collect the new commits as in step 2, adapt the section and the version, amend nothing: commit again, and run the checks again.
- With `main` checked out in the main checkout and a clean tree: `git -C <main checkout> merge --ff-only release/<date>`. With `main` checked out nowhere: `git fetch . release/<date>:main`. If the tree isn't clean or the fast-forward is refused, leave `main` alone and tell the user the branch is ready to merge.
- Then remove the worktree and the branch (`git worktree remove`, `git branch -d`).

## 6. Report

Short: old → new version per add-on (or "not released, nothing shipped changed"), the new CHANGELOG sections in full, entries you wrote without a `Changelog-` line, the test summary lines, and unmerged `feature/*`, `bugfix/*` and `fix/*` branches that are therefore not in this release. End with: `git push` publishes it; until then the texts can still be changed, and another `/release` folds this one in.
