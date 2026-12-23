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

**Not every change is a feature.** A bug fix, polish or an internal change that adds no new behaviour for users (a patch bump), and fixes of findings from `.review/`, take the **light track**: no folder, a test with the fix as CLAUDE.md requires, then `/feature verify`. If unsure, ask the user which track.

**Bugs found along the way are filed.** Every bug under `New bugs:` in an agent's final message (analyst, QA, verifier), and every bug this session runs into while implementing, is filed in `.bugs/` as soon as it turns up, as "Filing a bug" in `.bugs/README.md` says: checked in the code, the next free number, the index row, committed with the feature on its branch. It is not fixed inside the feature unless it blocks it (then with its own test, and its status set to `fixed in …`). Name the filed bugs in the reply at each gate and at the end.

## Arguments

- `"<idea>"`: start a new feature (step 0).
- `NNNN` (or the slug): continue that feature from its status.
- `list`: print the table of `.features/README.md` with each feature's status and next step. Nothing else.
- `verify`: the light track check of the current branch (see the end).

## 0. Start

1. `git status --short` and `git branch --show-current`. If the tree has changes that are not part of this feature, stop and ask the user what to do with them.
2. The next number: highest `NNNN` in `.features/` plus one (`0001` if none). A short English kebab-case slug from the idea.
3. If the idea is in `.docs/backlog.md`, use its wording and decisions there too, and link the backlog entry in the request.
4. Create the branch `feature/NNNN-slug` from the current `main` (or from the current branch if the user says so). Record the branch and base commit.
5. Create `.features/NNNN-slug/request.md` from `templates/request.md`: the user's words quoted, the date, status `analysing`. Add a row to the table in `.features/README.md`.

## 1. Analysis

Start the `feature-analyst` agent (Agent tool, `subagent_type: "feature-analyst"`) with: the repository root, the feature folder path, and anything the user said beyond the request. Wait for its result.

Then:

- Read `analysis.md` yourself. Check two or three of its claims about the code at the cited lines; if one is wrong, correct it in the file and say so.
- Set the status to `analysed`, add a log line, commit the folder: `Feature NNNN: analysis of <title>`.

## Gate A: the user decides

Show the user, short: the recommendation, the acceptance criteria (one line each), where it fits in the app, the versions affected, and the open questions. Ask the open questions with `AskUserQuestion` (the analyst's proposed default as the first, recommended option). Then **stop until the user answers**.

- **Approved** (possibly with changes): write the answers and any changed scope under "Decisions by the user" in `request.md`, and update the criteria in `analysis.md` to match. Status `approved`, commit `Feature NNNN: approved`. Go on to step 2 in the same turn unless the user wants to stop.
- **Parked or rejected:** status `parked`/`rejected` with the reason in `request.md`. Put a parked idea into the "Ideas" of `.docs/backlog.md` linking the folder; a rejected one into "Considered and dropped" there. Commit, and stop.

## 2. Tests first

Start the `feature-qa` agent with: the repository root, the feature folder path, the add-on(s) affected. Wait for its result.

Then check yourself:

- `git status --short` shows changes only in `tests/` folders, `shared/tests/`, `.tests/` and the feature folder. Undo anything else and tell the user.
- From each affected add-on folder, run the new tests: they fail, for the reasons in `test-plan.md`. Run the whole suite: only the new tests fail.

Commit the tests and `test-plan.md` (not `.tests/` while it is untracked): `Feature NNNN: tests for <title>`. Write that commit's sha as **QA commit** into `request.md`, status `tests-written`, commit.

## Gate B: the user approves the tests

Show the test plan's table (AC, case, test name) and anything the QA agent could not test. Ask whether to implement. **Stop until the user answers.** Changes they ask for go back to the QA agent (or a small edit by you, recorded in `test-plan.md`), then ask again.

## 3. Implementation

Status `implementing`. Implement in this session, following CLAUDE.md, the analysis and the user's decisions. If several approved features are implemented at once, give each its own worktree agent with the feature folder, its version numbers and decision number, as for any batch.

- **The QA tests are the target.** Don't change them to make them pass. If one is wrong, fix it only with a reason, and list it under "Tests changed after QA" in `implementation.md`. A change that alters an acceptance criterion goes back to the user first.
- Add tests for anything the implementation needs beyond the plan (helpers, error paths found on the way).
- Part of the change, as CLAUDE.md requires: version bump and `CHANGELOG.md` per add-on (minor for a feature), shared files edited in `shared/` and synced, migration and its test, German texts, `FIELD_LABELS`, translations, `architecture.md`, `DOCS.md`, the backlog item moved out.
- **The decision record:** write `.docs/decisions/<next free number>-<slug>.md` in the usual format from `analysis.md` (context, decision, consequences) plus the user's decisions, with a line `Feature folder: [.features/NNNN-slug](../../.features/NNNN-slug/)`, and add it to `.docs/README.md`. Link it in `request.md`.
- Run `pytest -q` in each affected add-on, `pytest -q -m ui` after frontend changes, `ruff check .` and `python tools/sync_shared.py --check` from the root. All green before you go on.
- Write `implementation.md` from the template. Commit (several commits are fine), status `verifying`.

## 4. Verification

Start the `feature-verifier` agent with: the repository root, the feature folder path, the base commit and the QA commit. Don't pass it your own summary of the work. Wait for its result.

- **Passed:** status `done`, log line, commit `Feature NNNN: verified`. Update the row in `.features/README.md`.
- **Failed:** status `implementing`. Fix the numbered points, update `implementation.md`, run the verifier again. After two failed rounds, stop and show the user what is still open.

## 5. Finish

Reply to the user with: the branch, the versions, the decision record, the verification table, the bugs filed along the way, and the manual checks from `test-plan.md` still to do on a real install. **Never push or merge**: the user merges the branch.

## Light track: `/feature verify`

For a fix on the current branch: find the base (`git merge-base HEAD main`), then start the `feature-verifier` agent with the repository root, the base commit, no feature folder and no QA commit, and the task "light track: check the release checklist, the tests and the diff; there are no acceptance criteria, check that the fix comes with a test that covers the fixed behaviour". Relay its report, and file the bugs under its `New bugs:` in `.bugs/`. Nothing is written to `.features/`.
