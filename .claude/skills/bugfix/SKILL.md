---
name: bugfix
description: Works through the known bugs in .bugs/ - one bug-fixer agent per bug, each in its own worktree and branch fix/BUG-NNN-slug, bugs on different files in parallel - and merges every fix that comes with a test into the run's branch bugfix/<date> in its own worktree, releases one patch version per changed add-on there, and fast-forwards main to it. Use when the user asks to fix the known bugs, the bugs in .bugs/, or types /bugfix. Args, none = all open bugs; "BUG-015 BUG-016" = those; "high"/"medium"/"low" = by severity; "plan" = show the waves only, change nothing.
---

# Fixing the known bugs

The bugs are in `.bugs/`, one file per bug, indexed in `.bugs/README.md` by severity. This skill fixes them on the **light track** of CLAUDE.md: for each bug, a test that fails first and then the fix. Each bug gets its **own branch `fix/BUG-NNN-slug` in its own worktree**. Bugs that touch different files run **in parallel**. Every branch that is fixed, tested and green is **merged into the run's branch `bugfix/<date>`** by this session. At the end there is **one release** on that branch: a patch bump and one CHANGELOG section per changed add-on, and the `.bugs/` index is updated; then the run's branch **lands on `main`** as a fast-forward. **Never push.**

**The run works in its own worktree** `../home-assistant-addon-meal-bugfix-<date>` on `bugfix/<date>`, never in the main checkout ("Parallel sessions" in CLAUDE.md, [0097](../../../.docs/decisions/0097-own-worktree-per-session.md)). Other sessions run at the same time: they may switch branches or merge features meanwhile, and nothing of this run may land on their branches. Every git command, test run, merge and commit below runs in the run's worktree (`git -C <run worktree>`, or `cd` there); the main checkout is only touched by the final fast-forward in step 6.

| Step | Who | Result |
|---|---|---|
| 1. Select and check | this session | the bug list, the baseline |
| 2. Decisions | **the user** | answers for bugs that need one |
| 3. Waves | this session | groups of bugs that don't share files |
| 4. Fix | one `bug-fixer` agent per bug, in a worktree | branch `fix/BUG-NNN-slug`, test + fix |
| 5. Check and merge | this session (+ `feature-verifier`, light track) | the branch merged into `bugfix/<date>`, the suites green |
| 6. Release | this session | version bump, CHANGELOG, `.bugs/` updated, `main` fast-forwarded |

## Arguments

- none: every bug with status `open`.
- `BUG-NNN …` (or just the numbers): those bugs, whatever their status.
- `high` / `medium` / `low`: the open bugs of that severity.
- `plan`: steps 1 to 3 only. Show the waves and the questions, change nothing: no worktree, no branch (read `main` with `git show main:<path>`, or in the main checkout without writing).

## 1. Select and check

1. **The run's worktree:** `git worktree add -b bugfix/<date> ../home-assistant-addon-meal-bugfix-<date> main` (date as `YYYY-MM-DD`; a second run the same day adds `-2`). If such a branch is left from an unfinished run, ask the user whether to continue it or start a new one. Don't switch the main checkout's branch or write into it, whatever it has checked out or changed. From here on, "the run's branch" is `bugfix/<date>` and every step runs in its worktree.
2. In the run's worktree, read `.bugs/README.md` and every selected bug file. Skip bugs whose status is `not a bug?` or `fixed …`, unless the user named them. List skipped bugs in the final report, with the reason.
3. For each bug, note: the add-on, the severity, and **the files it will touch**, from "Cause" and "Fix idea" (code, its test file, `shared/` paths, `DOCS.md`, decision records).
4. Note the `version:` of `meal_planner/config.yaml` and `nutrition_tracker/config.yaml`.
5. **Baseline:** in the run's worktree, in both add-on folders, run `python -m pytest -q`, and from the root `ruff check .` and `python tools/sync_shared.py --check`. Tests that already fail on `main` are written down and passed to the agents, so nobody blames a fix for them. If the baseline is badly broken, stop and show the user.

## 2. Decisions by the user

Some bugs can't be fixed without the user:

- the status or the file says *product decision*, *intended*, or *whether … is wanted*;
- the "Fix idea" offers options that differ in what the user sees (a new endpoint or only a client check, refuse or allow, a new notice, a change to behaviour fixed by a decision record);
- the fix would contradict an accepted decision in `.docs/decisions/`.

A bug file with a section `## Decision by the user` is already decided: pass that section on and don't ask again. Ask the rest **before** starting any agent, with `AskUserQuestion` (at most 4 questions a call, so several calls if needed). Use the bug file's recommended fix as the first, recommended option. Write each answer into its bug file as `## Decision by the user (<date>)` before the "Fix idea" and commit the bug files on the run's branch, so a later run doesn't ask again. A bug the user parks or rejects is skipped. Bugs without open questions need no confirmation: the user asked to fix them.

## 3. Waves

Group the bugs into waves:

- Within a wave, **no two bugs touch the same file**. Test files count too: two fixes that add tests to the same `tests/test_ui.py` merge cleanly in most cases, so that overlap is allowed, but two changes to the same source file are not. `shared/app/...` counts as the file in both add-ons.
- Put the high-severity bugs in the first wave. Keep the bugs that `.bugs/README.md` says depend on each other in order (e.g. "merge batch 2 first").
- At most **5 agents a wave**. More bugs go into the next wave.
- Decide now whether a fix needs a decision record (a changed decided behaviour). Hand out the numbers up front: the first from `python tools/next_number.py decision` (it counts every branch and worktree), counting up, so parallel agents and sessions don't collide.

Show the user the waves as a table (wave, bug, severity, add-on, files) in one short message, then go on. With `plan`, stop here.

## 4. Fix: one agent per bug

For each wave, start one agent per bug **in one message**, so they run in parallel: Agent tool with `subagent_type: "bug-fixer"` and `isolation: "worktree"`. The prompt holds:

- the repository root and the bug file path;
- the branch name `fix/BUG-NNN-slug` (the bug file's name without `.md`), and its **base: the run's branch `bugfix/<date>`** (the agent's worktree may start from whatever the main checkout had, so the agent branches from the named base explicitly);
- the user's decisions for this bug, word for word, and a decision record number if it gets one;
- the tests that already failed in the baseline;
- the files the other bugs of this wave touch, with "don't change these".

Don't pass your own idea of the fix beyond what the bug file and the user say. Wait for the notifications. Don't fix a bug of a running agent yourself.

## 5. Check and merge

When an agent ends, read its report. **New bugs first:** every bug under `New bugs:` in a fixer's or a verifier's report, and every bug you notice yourself while checking (a flaky test, a gap the verifier names, a wrong doc), is filed at once on the run's branch as "Filing a bug" in `.bugs/README.md` says: checked in the code, not already in the index, the number from `python tools/next_number.py bug`, its own commit. Don't wait for the release and don't ask first. A new bug that a running fix touches goes to that fixer only if it blocks the fix; otherwise it waits for the next `/bugfix`. Then, per branch:

1. **Result.** `already fixed`: note it for step 6, remove the worktree, no merge. `needs a decision`: ask the user (`AskUserQuestion`), then continue the agent with `SendMessage` with the answer, or skip the bug. `blocked`: note why, skip it.
2. **Look at the branch yourself.** `git log --oneline bugfix/<date>..fix/BUG-NNN-slug` (only the agent's own commits) and `git diff bugfix/<date>...fix/BUG-NNN-slug --stat`:
   - a test was added or changed for the bug (except a docs-only bug the agent named as such);
   - no `version` change, no `CHANGELOG.md`, nothing in `.bugs/`, no file outside the bug's scope that another bug of this wave owns;
   - shared files changed in `shared/` and in both add-ons alike.

   Send what's wrong back to the agent with `SendMessage`.
3. **The test catches the bug.** In the branch's worktree (`git worktree list` shows its path), check out the run's branch's version of the changed **non-test** files (`git -C <worktree> checkout bugfix/<date> -- <files>`), run the new test and see it fail. Then `git -C <worktree> checkout HEAD -- <files>` to restore them. Skip this for docs-only fixes.
4. **Independent check.** Start the `feature-verifier` agent on the light track (see `/feature verify`) for the branch: the repository root, the worktree path, the base `git merge-base bugfix/<date> fix/BUG-NNN-slug`, no feature folder, no QA commit. Tell it that **the version bump and the CHANGELOG are made later for all fixes together, so that check is skipped**, and give it the bug file as what the fix must do. Run the verifiers of one wave in parallel. A failed verification goes back to the bug-fixer agent with the numbered points. After two failed rounds, skip the bug and report it.
5. **Merge** into the run's branch, in the run's worktree, one branch after the other: `git merge --no-ff fix/BUG-NNN-slug -m "Merge fix BUG-NNN: <title>"` with the attribution line. On a conflict:
   - in test files, or adjacent additions: resolve it yourself, keep both sides;
   - in code: `git merge --abort`, and have the agent rebase its branch on the current run's branch (`SendMessage`), run its suites again, then merge.
6. **After the wave:** in each changed add-on, `python -m pytest -q` (and `-m ui` if a frontend file changed), and from the root `ruff check .` and `python tools/sync_shared.py --check`. If something fails that the baseline didn't: find the merge that caused it. Fix it in a commit on the run's branch if it is small. Otherwise `git revert -m 1 <merge>` and send the bug back to its agent. **No `reset --hard`.**
7. **Clean up** the merged branches' worktrees and branches, from the run's worktree: `git worktree remove <path>`, `git branch -d fix/BUG-NNN-slug` (only `-d`, which refuses unmerged branches), and the agent's `worktree-agent-*` branch if one was made. Branches that weren't merged stay, and the report names them.

Then start the next wave from the updated run's branch.

## 6. Release

After the last wave, if at least one fix was merged, in the run's worktree:

0. **Catch up with `main`:** other sessions may have merged or released meanwhile. `git merge main` into the run's branch (resolve conflicts as in step 5), and check the bug numbers filed in this run against `python tools/next_number.py bug`: a number another branch took meanwhile is renumbered here (file, index row, links). The versions below are read after this merge.
1. **Versions:** a patch bump in `config.yaml` for each add-on whose shipped files changed (`app/`, `config.yaml`, `DOCS.md`, `translations/`). A change under `shared/app/` bumps both. Changes only to tests, `.docs/` or the root bump nothing.
2. **CHANGELOG:** one new section `## <version>` at the top of each bumped add-on's `CHANGELOG.md`, with the agents' `Changelog:` lines as a list, most severe first, in the style of the sections below.
3. **`.bugs/`:** in each fixed bug file set the status line to `fixed in <add-on> <version>` (`fixed in both <x> / <y>` when both changed; `fixed (docs)` when nothing was bumped); `already fixed` ones get `fixed before <version>, found by /bugfix`. In `.bugs/README.md` move their rows from the severity tables to a section `## Fixed` (bug, add-on, title, version), and drop them from "Suggested fix batches". Write the user's answers for parked or rejected bugs into those bug files. Bugs found during the run are already filed (step 5); add any that are still missing.
4. Run `python -m pytest -q` in both add-ons (`test_addon.py` checks version and CHANGELOG), `ruff check .`, `python tools/sync_shared.py --check`.
5. Commit on the run's branch: `Release fixes: Essensplaner <x>, Ernährungstagebuch <y>`, a body that lists the bug numbers, and the attribution line. **Don't push.**
6. **Land on `main`** as a fast-forward, so `main` gets exactly the tested state:
   - `main` not checked out anywhere: `git fetch . bugfix/<date>:main` (fast-forward only).
   - `main` checked out in the main checkout with a clean tree: `git -C <main checkout> merge --ff-only bugfix/<date>`.
   - If `main` moved again since step 0, go back to step 0 (merge, suites, retry). If the main checkout has `main` with uncommitted changes, or the fast-forward is refused, leave `main` alone and tell the user the branch is ready to merge.
7. Once `main` has it: remove the run's worktree and branch (`git worktree remove ../home-assistant-addon-meal-bugfix-<date>`, `git branch -d bugfix/<date>`).

## 7. Report

Reply to the user, short:

- a table: bug, title, result (merged / already fixed / skipped / blocked / not merged), branch, test;
- the new versions, the suite summary lines after the release, and whether `main` was fast-forwarded (or which branch is left to merge);
- the bugs still open and why, the branches that remain, and the bugs filed during this run (number, severity, title);
- the manual checks worth doing on a real install (from the bug files' "Steps to reproduce" of the merged high-severity fixes).

Pushing is up to the user.
