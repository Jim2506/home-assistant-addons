---
name: feature
description: Runs a new idea or feature request for the add-ons through the repository's feature workflow - analysis (feature-analyst), approval, failing tests first (feature-qa), approval, implementation, independent verification (feature-verifier) - documented in .features/NNNN-slug/. Use when the user brings a new idea, feature request or change of behaviour, types /feature, or asks to continue or verify a feature. Args, "<idea>" starts one; "NNNN" continues one; "list" shows all; "verify" checks a small fix without a folder.
---

# Feature workflow

Every new idea or feature goes through five steps, each documented in its folder `.features/NNNN-slug/` (decision [0088](../../../.docs/decisions/0088-feature-workflow.md)):

| Step | Who | Writes | Status after |
|---|---|---|---|
| 1. Analysis | `feature-analyst` agent | `analysis.md` | `analysed` |
| Gate A | **the user** approves scope and answers the open questions | `request.md` | `approved` / `parked` / `rejected` |
| 2. Tests first | `feature-qa` agent | `test-plan.md`, failing tests | `tests-written` |
| Gate B | **the user** approves the test plan | | `implementing` |
| 3. Implementation | this session (or a worktree agent) | code, docs, `implementation.md` | `verifying` |
| 4. Verification | `feature-verifier` agent | `verification.md` | `done`, or back to `implementing` |

The status is the `**Status:**` line in `request.md`, mirrored in the table of `.features/README.md`. Templates are in `templates/` next to this file.

**Each feature works in its own worktree** `../home-assistant-addon-meal-NNNN` on its own branch, never in the main checkout ("Parallel sessions" in CLAUDE.md, [0097](../../../.docs/decisions/0097-own-worktree-per-session.md)): other sessions run at the same time, and switching or committing in the main checkout would move their work too. From step 0 on, every command, file and commit of the feature happens in that worktree, and "the repository root" given to the agents below is the worktree's path. New bug and decision numbers come from `python tools/next_number.py bug` / `decision`.

**Not every change is a feature.** A bug fix, polish or an internal change that adds no new behaviour for users, and fixes of findings from `.review/`, take the **light track**: no folder, a test with the fix as CLAUDE.md requires, then `/feature verify`. If unsure, ask the user which track.

**Bugs found along the way are filed.** Every bug under `New bugs:` in an agent's final message (analyst, QA, verifier), and every bug this session runs into while implementing, is filed in `.bugs/` as soon as it turns up, as "Filing a bug" in `.bugs/README.md` says: checked in the code, the next free number, the index row, committed with the feature on its branch. It is not fixed inside the feature unless it blocks it (then with its own test, and its status set to `fixed, unreleased (<add-on>)`). Name the filed bugs in the reply at each gate and at the end.

## Arguments

- `"<idea>"`: start a new feature (step 0).
- `NNNN` (or the slug): continue that feature from its status, in its worktree `../home-assistant-addon-meal-NNNN`. If the worktree is gone, add it again for the branch: `git worktree add ../home-assistant-addon-meal-NNNN feature/NNNN-slug`. A feature that is `done` and already merged into `main`: remove its worktree and branch (`git worktree remove`, `git branch -d`) and say so.
- `list`: print the table of `.features/README.md` with each feature's status and next step. Nothing else.
- `verify`: the light track check of a fix branch (see the end).

## 0. Start

1. The number: `python tools/next_number.py feature` (it counts the features on every branch and in every worktree). A short English kebab-case slug from the idea.
2. If the idea is in `.docs/backlog.md`, use its wording and decisions there too, and link the backlog entry in the request.
3. Create the worktree and the branch from `main` (from another branch only if the user says so): `git worktree add -b feature/NNNN-slug ../home-assistant-addon-meal-NNNN main`. Don't switch the branch of the main checkout, and don't touch its working tree. Record the branch, the worktree and the base commit.
4. In the worktree, create `.features/NNNN-slug/request.md` from `templates/request.md`: the user's words quoted, the date, status `analysing`. Add a row to the table in `.features/README.md`.

## 1. Analysis

Start the `feature-analyst` agent (Agent tool, `subagent_type: "feature-analyst"`) with: the repository root (the feature's worktree), the feature folder path, and anything the user said beyond the request. Wait for its result.

Then:

- Read `analysis.md` yourself. Check two or three of its claims about the code at the cited lines; if one is wrong, correct it in the file and say so.
- Set the status to `analysed`, add a log line, commit the folder: `Feature NNNN: analysis of <title>`.

## Gate A: the user decides

Show the user, short: the recommendation, the acceptance criteria (one line each), where it fits in the app, the add-ons affected, and the open questions. Ask the open questions with `AskUserQuestion` (the analyst's proposed default as the first, recommended option). Then **stop until the user answers**.

- **Approved** (possibly with changes): write the answers and any changed scope under "Decisions by the user" in `request.md`, and update the criteria in `analysis.md` to match. Status `approved`, commit `Feature NNNN: approved`. Go on to step 2 in the same turn unless the user wants to stop.
- **Parked or rejected:** status `parked`/`rejected` with the reason in `request.md`. Put a parked idea into the "Ideas" of `.docs/backlog.md` linking the folder; a rejected one into "Considered and dropped" there. Commit, and stop.

## 2. Tests first

Start the `feature-qa` agent with: the repository root (the feature's worktree), the feature folder path, the add-on(s) affected. Wait for its result.

Then check yourself:

- `git status --short` shows changes only in `tests/` folders, `shared/tests/`, `.tests/` and the feature folder. Undo anything else and tell the user.
- From each affected add-on folder, run the new tests: they fail, for the reasons in `test-plan.md`. Run the whole suite: only the new tests fail.

Commit the tests and `test-plan.md` (not `.tests/` while it is untracked): `Feature NNNN: tests for <title>`. Write that commit's sha as **QA commit** into `request.md`, status `tests-written`, commit.

## Gate B: the user approves the tests

Show the test plan's table (AC, case, test name) and anything the QA agent could not test. Ask whether to implement. **Stop until the user answers.** Changes they ask for go back to the QA agent (or a small edit by you, recorded in `test-plan.md`), then ask again.

## 3. Implementation

Status `implementing`. Implement in this session, following CLAUDE.md, the analysis and the user's decisions. If several approved features are implemented at once, each works in its own feature worktree (a session or an agent per feature) with its decision number.

- **The QA tests are the target.** Don't change them to make them pass. If one is wrong, fix it only with a reason, and list it under "Tests changed after QA" in `implementation.md`. A change that alters an acceptance criterion goes back to the user first.
- Add tests for anything the implementation needs beyond the plan (helpers, error paths found on the way).
- Part of the change, as CLAUDE.md requires: the CHANGELOG text as `Changelog-Feature(<add-on>): …` / `Changelog-Fix(<add-on>): …` lines in the commit message (no version bump, no `CHANGELOG.md`: `/release` makes them, [0099](../../../.docs/decisions/0099-one-release-for-all-changes.md)), shared files edited in `shared/` and synced, migration and its test, German texts, `FIELD_LABELS`, translations, `architecture.md`, `DOCS.md`, the backlog item moved out.
- **The decision record:** write `.docs/decisions/<number from python tools/next_number.py decision>-<slug>.md` in the usual format from `analysis.md` (context, decision, consequences) plus the user's decisions, with a line `Feature folder: [.features/NNNN-slug](../../.features/NNNN-slug/)`, and add it to `.docs/README.md`. Link it in `request.md`.
- Run `pytest -q` in each affected add-on, `pytest -q -m ui` after frontend changes, `ruff check .` and `python tools/sync_shared.py --check` from the root. All green before you go on.
- Write `implementation.md` from the template. Commit (several commits are fine), status `verifying`.

## 4. Verification

Start the `feature-verifier` agent with: the repository root (the feature's worktree), the feature folder path, the base commit and the QA commit. Don't pass it your own summary of the work. Wait for its result.

- **Passed:** status `done`, log line, commit `Feature NNNN: verified`. Update the row in `.features/README.md`.
- **Failed:** status `implementing`. Fix the numbered points, update `implementation.md`, run the verifier again. After two failed rounds, stop and show the user what is still open.

## 5. Finish

Before the reply, make the branch ready to merge, in the worktree: if `main` moved since the base commit, merge `main` into the branch and resolve what parallel work took meanwhile: bug, feature or decision numbers another branch took (check with `python tools/next_number.py`, renumber yours, fix the links). Run the suites again.

Reply to the user with: the branch and the worktree, the `Changelog-` lines, the decision record, the verification table, the bugs filed along the way, and the manual checks from `test-plan.md` still to do on a real install. **Never push or merge**: the user merges the branch, and `/release` puts it into a version. Once it is merged, the worktree and the branch are removed (`git worktree remove ../home-assistant-addon-meal-NNNN`, `git branch -d feature/NNNN-slug`), by this session if the user asks, else at the next `/feature NNNN`.

## Light track: `/feature verify`

For a fix on a branch (the one the user names, or the branch of the session's own worktree; never by switching the main checkout): find the base (`git merge-base <branch> main`), then start the `feature-verifier` agent with the repository root (the worktree that has the branch checked out), the base commit, no feature folder and no QA commit, and the task "light track: check the release checklist, the tests and the diff; there are no acceptance criteria, check that the fix comes with a test that covers the fixed behaviour". Relay its report, and file the bugs under its `New bugs:` in `.bugs/` on that branch. Nothing is written to `.features/`.
