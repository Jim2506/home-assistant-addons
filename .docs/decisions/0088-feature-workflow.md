# 0088: A fixed workflow for new features: analysis, tests first, implementation, verification

- **Status:** accepted
- **Date:** 2026-12-22
- **Amended by:** [0097](0097-own-worktree-per-session.md): each feature's branch lives in its own worktree, not in the main checkout; [0099](0099-one-release-for-all-changes.md): no version bump or CHANGELOG section per feature, `/release` makes them
- **Context of:** the decision records (this folder), [.review/](../../.review/) and the `addon-review` skill, `.docs/backlog.md`

## Context

- **Features went from idea to code in one step.** The analysis of a request (does it fit the architecture, the decisions, the UI of both add-ons) happened in the session that also built it, and was written down only afterwards, in the decision record.
- **Tests were written alongside the code** by the same session, so they tended to confirm what was built rather than what was asked for.
- **Nothing checked a feature against its request** once it was built. The release checklist of CLAUDE.md (version, changelog, shared files, migrations, docs) was followed from memory.
- **There was no place for a feature in progress.** The backlog holds ideas, the decision records hold finished decisions; the plan, the open questions and the user's answers in between lived only in a conversation.

## Decision

- **Every new idea or feature runs through five steps**, run by the `/feature` skill ([.claude/skills/feature/](../../.claude/skills/feature/SKILL.md)):
  1. **Analysis** by the `feature-analyst` agent: the need, the fit with the whole app and the architecture, options, **acceptance criteria** (`AC-n`), risks, open questions, a recommendation. It changes no code.
  2. **The user approves** the scope and answers the open questions (or parks or rejects the idea).
  3. **Tests first** by the `feature-qa` agent: a test plan per criterion and the test code, which must fail before the implementation, each for the right reason. It edits only test files.
  4. **The user approves** the tests; then the **implementation**, in the main session (or a worktree agent per batch). The QA tests are the target and are not changed without a recorded reason.
  5. **Verification** by the `feature-verifier` agent, which did not build it and doesn't get a summary of it: each criterion against the code and the tests, the tests unchanged since QA, all test runs, the release checklist. It changes no code. A failed verification goes back to step 4.
- **Each feature gets a folder `.features/NNNN-slug/`** (committed): `request.md` (the user's words, status, branch, commits, the user's decisions), `analysis.md`, `test-plan.md`, `implementation.md`, `verification.md`. `.features/README.md` lists all of them with their status. Features are numbered on their own, not with the decisions.
- **Each feature has its own branch** `feature/NNNN-slug`, a commit per step. The user merges; nothing is pushed.
- **The decision record stays the lasting "why".** It is written during the implementation from the analysis and the user's decisions, and links the feature folder. The folder is the working file; the decision is what later sessions read first.
- **Light track for small changes.** Bug fixes, polish, internal changes without new behaviour (patch bumps) and fixes of review findings get no folder: a test with the fix, then `/feature verify`, which runs the verifier's checklist on the branch.

## Consequences

- A feature costs two agent runs and one verifier run more than before, and waits twice for the user. The light track keeps small changes as cheap as before.
- The acceptance criteria are fixed before any code exists, so the tests and the verification check the request, not the implementation.
- Committing tests that fail is only allowed on a feature branch between the QA and the implementation steps; `main` stays green.
- A feature can be continued in a new session from its folder and status alone.
- `.features/` and `.review/` are both working folders: the review feeds the light track (and sometimes a feature), the feature folders feed the decision records.
