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

- 2026-12-22 (from the backlog): private per person; shown only for a window at the end of the year; each add-on shows its own review and works without the other; nothing goes over the link (0042).
- 2026-12-23 (Gate A):
  - **Window:** 15 December to 10 January. In December the year so far ("Stand: …"), in January the whole previous year.
  - **Announcement, the same in both apps:** a **prominent card at the top of the first view** (Sammlungen in the Essensplaner, Übersicht in the Ernährungstagebuch) during the window. The card can be closed; afterwards the review stays reachable through a less prominent entry: the ⋮ "Mehr" row in the Essensplaner, the Profil row in the tracker. No ⋮ dot. Replaces the analysis' AC-10/AC-11 entry points (updated in analysis.md).
  - **New recipes:** first cooked ever in that year, by the plan; hidden in the first year of use.
  - **Meat and fish:** total in kg plus the number of dishes with and without, no judgement (analysis default, not objected to).
  - **Days without a plan:** counted from the year's first planned day (analysis default, not objected to).
  - **Parked** by the user. Resume with `/feature 0001`: approval, then tests.

## Scope: the sections of the review

Confirmed by the user on 2026-12-23. Both pages have the same order: number tiles, a ranked list, the app's own sections, a small-print line on what counts.

### Essensplaner (the household; everyone sees the same)

| Section | What it shows |
|---|---|
| **Number tiles** | Mahlzeiten (all plan entries), gekocht (entries with a recipe, without leftover days), Kochzeit in hours, Tage mit Plan (e.g. 301 / 357), verschiedene Rezepte, davon neu |
| **Am häufigsten gekocht** | Top 5 recipes with picture and count ("9×") |
| **Neu ausprobiert** | Up to 5 recipes first cooked ever in that year; hidden in the first year of use |
| **Lieblingssammlungen** | Top 3 collections by how often their recipes were cooked |
| **Lieblings-Tags** | Top 3 tags, counted the same way |
| **Fleisch & Fisch** | Total in kg (scaled to the planned servings) and the number of dishes with and without, no judgement |
| **Small print** | "Vergangene Tage im Plan zählen als gekocht", plus how many dishes had no times and how many ingredients had no known weight |

### Ernährungstagebuch (only the person's own data)

| Section | What it shows |
|---|---|
| **Number tiles** | Tage eingetragen, Ø kcal pro Tag against the goal, Ø Eiweiß / Kohlenhydrate / Fett against the goals, the weight change (e.g. −3,2 kg) |
| **Am häufigsten gegessen** | Top 5 products, own recipes and Essensplaner recipes (quick entries left out) |
| **Aus dem Essensplaner** | Meals from the Essensplaner, and of them those through "Gegessen?"; only when there are any |
| **Small print** | "Nur du siehst diesen Rückblick"; the average counts only days with entries and compares with today's goals |

Not in it, because the data can't support it: recipes added (no creation date), shopping statistics (the list keeps no history), a comparison with the year before, a goal history.

## Log

- 2026-12-21: idea added to the backlog.
- 2026-12-23: feature started.
- 2026-12-23: analysed (recommendation: go); waiting for the user's decisions.
- 2026-12-23: parked by the user at Gate A; decisions on window, tracker card and "new" recorded.
- 2026-12-23: decided that the Essensplaner gets the same closable card (still parked).
- 2026-12-23: the sections of the review confirmed as scope; AC-10/AC-11 updated to the card (still parked).
