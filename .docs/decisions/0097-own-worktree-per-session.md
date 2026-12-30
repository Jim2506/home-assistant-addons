# 0097: Every session works in its own worktree and branch; the main checkout stays on main

- **Status:** accepted
- **Date:** 2026-12-28
- **Amended by:** [0099](0099-one-release-for-all-changes.md): `/bugfix` no longer releases; `/release` does, in its own worktree
- **Context of:** [0088](0088-feature-workflow.md) (feature workflow), the `/bugfix`, `/feedback` and `/addon-review` skills, `.bugs/README.md`

## Context

Several sessions and agents now work on this repository at the same time: a `/bugfix` run with its fixer and verifier agents, one or more `/feature` sessions, `/feedback`. On 2026-12-28 this went wrong in three ways:

- **A session switched the shared checkout.** `/feature` created its branch with a checkout in the main working copy. A `/bugfix` run working in the same copy then committed two bug files and a fix merge onto that feature branch instead of `main`; it had to copy them over and finish in a worktree of its own.
- **Numbers were taken twice.** Each session took "the highest number plus one" from the branch it had: two different bugs became BUG-069 (one was renumbered to BUG-075), and a feature branch based on an older `main` saw decisions only up to 0094 while `main` had 0096.
- **Uncommitted files went where they shouldn't.** `/feedback` and `/addon-review` left their files uncommitted in whatever branch the main checkout had, where another session's commit could take them along.

The skills were written for one session at a time.

## Decision

- **The main checkout stays on `main`.** No skill switches its branch, commits there or merges there; the only write is the fast-forward that lands a finished `/bugfix` run, or a merge the user asks for.
- **Every skill that writes works in its own worktree beside the repository** (`../home-assistant-addon-meal-<name>`), on its own branch from `main`:
  - `/feature`: `../…-NNNN` on `feature/NNNN-slug`; the user merges (as in 0088). Before handing over, the session merges the current `main` in and resolves versions, changelog sections and numbers that parallel work took.
  - `/bugfix`: `../…-bugfix-<date>` on `bugfix/<date>`. The fixer agents branch from it (named explicitly in their prompt, since an agent's worktree starts from whatever the main checkout has), the fixes, the bug files found on the way and the release are committed there, and at the end the run merges the current `main` in, runs the suites and fast-forwards `main`.
  - `/feedback` and `/addon-review`: `../…-feedback-<date>` / `../…-review-<date>` on `feedback/<date>` / `review/<date>`. They now commit their files on that branch (they used to leave them uncommitted) and remove the worktree; the user looks through the branch and merges it.
- **Agents work only in the repository root their prompt names** and never switch branches.
- **New bug, feature and decision numbers come from `tools/next_number.py`**, which counts every local branch and the files in every worktree. Before a branch lands on `main`, the numbers are checked again and a clash is renumbered on the branch.
- A session removes its worktree and branch once the branch is merged.

## Consequences

- Sessions no longer move each other's work, and `main` only gets finished, tested states: a feature merge by the user, or a `/bugfix` release as one fast-forward.
- Each worktree needs its own Python environment only if dependencies differ; the tests run from any worktree as from the main checkout.
- Worktree folders pile up beside the repository if a session ends early; `git worktree list` shows them, and `/feature NNNN` removes the worktree of a merged feature.
- Branches that run in parallel still conflict where they change the same files, and in versions and changelogs. The merge of `main` before handing over makes the branch's owner resolve that, not the user.
- `/feedback` and `/addon-review` files now arrive as a branch to merge instead of uncommitted files: the user looks through `git diff main...<branch>`.
