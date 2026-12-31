# Features

One folder per new idea or feature, from the request to the verification ([decision 0088](../.docs/decisions/0088-feature-workflow.md)). Start one with `/feature "<idea>"`, continue one with `/feature NNNN`; the steps are in [.claude/skills/feature/SKILL.md](../.claude/skills/feature/SKILL.md).

Each folder holds:

- `request.md`: the request in the user's words, the status, the branch, the base and QA commits, the user's decisions, a log
- `analysis.md`: the need, the fit with the app and the architecture, the options, the **acceptance criteria** (`AC-n`), the recommendation (feature-analyst)
- `test-plan.md`: the test cases per criterion, written with the failing tests before the implementation (feature-qa)
- `implementation.md`: the commits, deviations from the analysis, tests changed after QA
- `verification.md`: each criterion with its evidence, the test runs, the release checklist (feature-verifier)

When a feature is done, its lasting "why" is the decision record in [.docs/decisions/](../.docs/decisions/), which links back here. Bug fixes, polish and review findings don't get a folder (light track: `/feature verify`).

Status: `proposed` (written by the `addon-review` or `feedback` skill: only `request.md`, not analysed, no branch yet) → `analysing` → `analysed` → (user) `approved` → `tests-written` → (user) `implementing` → `verifying` → `done`; or `parked` / `rejected` after the analysis.

| # | Feature | Status | Add-on(s) | Decision |
|---|---|---|---|---|
| [0001](0001-year-in-review/) | Year in review | parked | both | |
| [0002](0002-fill-week-by-portions/) | „Woche füllen“ plans by portions, not one recipe per day | done | Essensplaner | [0093](../.docs/decisions/0093-fill-week-leftover-days.md) |
| [0003](0003-swipe-to-delete-entry/) | Swipe left on a diary entry to delete it | done | Ernährungstagebuch | [0094](../.docs/decisions/0094-swipe-to-delete-diary-entry.md) |
| [0004](0004-recently-entered-all-meals/) | „Eintragen“ shows what was entered recently in any meal | done | Ernährungstagebuch | [0095](../.docs/decisions/0095-recent-from-other-meals.md) |
| [0005](0005-reslot-entries-on-slot-times/) | Changing „Mittag ab“ / „Abend ab“ moves the existing entries | done | Ernährungstagebuch | [0096](../.docs/decisions/0096-slot-times-move-entries.md) |
| [0006](0006-off-pick-loading-indicator/) | A visible „lädt“ state while an Open Food Facts product is added (and other slow actions) | done | both (shared UI) | [0098](../.docs/decisions/0098-busy-state-on-slow-actions.md) |
| [0007](0007-faster-off-pick/) | A faster Open Food Facts pick | verifying | both | [0106](../.docs/decisions/0106-a-faster-open-food-facts-pick.md) |
| [0008](0008-move-meal-day-tiles/) | Moving a planned meal: tap the day instead of a long dropdown | done | Essensplaner | [0102](../.docs/decisions/0102-move-a-meal-by-tiles.md) |
| [0009](0009-plan-leftovers-afterwards/) | Plan a meal's leftovers for another day afterwards | done | Essensplaner | [0100](../.docs/decisions/0100-plan-leftovers-afterwards.md) |
| [0010](0010-mark-completed-days/) | Mark completed days in color, e.g. green when the kcal goal was kept | done | Ernährungstagebuch | [0101](../.docs/decisions/0101-mark-kept-days.md) |
