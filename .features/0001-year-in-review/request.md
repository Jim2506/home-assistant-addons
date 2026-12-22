# 0001: Year in review

- **Status:** analysed
- **Requested:** 2026-12-21 (idea), 2026-12-23 (feature started)
- **Branch:** feature/0001-year-in-review
- **Base commit:** 1e65b31
- **QA commit:** (not yet)
- **Decision record:** (not yet)

## Request

> Year in review

Started with `/feature "Year in review"` on 2026-12-23. The idea is in [.docs/backlog.md](../../.docs/backlog.md) under "Ideas" (asked for 2026-12-21), with these points already settled there:

- **Year in review** across both add-ons. Decided (2026-12-22): **private** per person, and **only shown for a while at the end of the year** (e.g. from mid-December into early January; the exact window is still open), not all year round:
  - Essensplaner, from the plan (past days count as cooked, as "Zuletzt gekocht" does): the most cooked dishes, new recipes tried, favourite collections and tags, how much meat and fish (ingredients of "Fleisch & Fisch", in grams where the units allow), time spent cooking (`facts` working and cooking time per planned meal), meals planned vs. days without a plan.
  - Ernährungstagebuch, per person: average kcal and macros against the goals, most eaten products, weight change, how many meals came from the Essensplaner ("Gegessen?").
  - Private: each HA user sees only their own review. The Essensplaner's numbers belong to the household and show the same in everyone's review; the diary's are that person's alone and never reach anyone else.
  - In each add-on (decided 2026-12-22): the Essensplaner shows its review, the Ernährungstagebuch its own; each works without the other, and no review data goes over the link (0042).

## Decisions by the user

- 2026-12-22: private per person; shown only for a window at the end of the year (window still open); each add-on shows its own review, nothing over the link (from the backlog).

## Log

- 2026-12-21: idea added to the backlog.
- 2026-12-23: feature started.
- 2026-12-23: analysed (recommendation: go); waiting for the user's decisions.
