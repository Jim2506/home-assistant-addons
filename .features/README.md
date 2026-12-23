# Features

One folder per new idea or feature, from the request to the verification ([decision 0088](../.docs/decisions/0088-feature-workflow.md)). Start one with `/feature "<idea>"`, continue one with `/feature NNNN`; the steps are in [.claude/skills/feature/SKILL.md](../.claude/skills/feature/SKILL.md).

Each folder holds:

- `request.md`: the request in the user's words, the status, the branch, the base and QA commits, the user's decisions, a log
- `analysis.md`: the need, the fit with the app and the architecture, the options, the **acceptance criteria** (`AC-n`), the recommendation (feature-analyst)
- `test-plan.md`: the test cases per criterion, written with the failing tests before the implementation (feature-qa)
- `implementation.md`: the commits, deviations from the analysis, tests changed after QA
- `verification.md`: each criterion with its evidence, the test runs, the release checklist (feature-verifier)

When a feature is done, its lasting "why" is the decision record in [.docs/decisions/](../.docs/decisions/), which links back here. Bug fixes, polish and review findings don't get a folder (light track: `/feature verify`).

Status: `proposed` (written by the `addon-review` skill: only `request.md`, not analysed, no branch yet) → `analysing` → `analysed` → (user) `approved` → `tests-written` → (user) `implementing` → `verifying` → `done`; or `parked` / `rejected` after the analysis.

| # | Feature | Status | Add-on(s) | Decision |
|---|---|---|---|---|
| [0001](0001-year-in-review/) | Year in review | parked | both | |
