# 0001: Year in review

- **Status:** parked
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
- 2026-12-23 (Gate A):
  - **Window:** 15 December to 10 January. In December the year so far, in January the whole previous year.
  - **Ernährungstagebuch announcement** (changes AC-11): a **prominent card at the top of the first view** (Übersicht) during the window. The card can be closed; afterwards the review stays reachable through a less prominent entry (e.g. the Profil row). When resumed, decide whether the Essensplaner gets the same card for consistency (AC-10 proposes the ⋮ row with a dot).
  - **New recipes:** first cooked ever in that year, by the plan; hidden in the first year of use.
  - Not asked, taken as analysed unless the user objects: meat and fish as kg plus meals with and without, no judgement; days without a plan counted from the year's first planned day.
- 2026-12-23: **the Essensplaner gets the same card** at the top of its first view (Sammlungen), closable, then reachable through the less prominent entry (the ⋮ "Mehr" row): the same look and behaviour in both apps. Changes AC-10 (no ⋮ dot).
  - **Parked** by the user. Resume with `/feature 0001`: update AC-10/AC-11 to the card decision (both apps), then approval and tests.

## Log

- 2026-12-21: idea added to the backlog.
- 2026-12-23: feature started.
- 2026-12-23: analysed (recommendation: go); waiting for the user's decisions.
- 2026-12-23: parked by the user at Gate A; decisions on window, tracker card and "new" recorded.
- 2026-12-23: decided that the Essensplaner gets the same closable card (still parked).
