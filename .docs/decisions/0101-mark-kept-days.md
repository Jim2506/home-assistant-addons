# 0101: A past day that kept the kcal goal is green

- **Status:** accepted
- **Date:** 2026-12-30
- **Extends:** [0039](0039-tracker-overview-and-own-recipes.md)
- **Feature folder:** [.features/0010-mark-completed-days](../../.features/0010-mark-completed-days/)

## Context

User feedback: completed days should stand out in color, for example green when the kcal goal was kept. So far a day over the goal was red, and every other day had the primary color, whether it was finished, still running or hardly filled in.

The marks also disagreed near the goal (BUG-093): the ring and the week's bar compared unrounded values, while the gauge, the Tagebuch and the table rounded first, in different directions.

## Decision

- **One function judges a day**, `goalMark()` in `week.js`, for all four marks (user decision: all four): the ring of the week strip, the bar in „Deine Woche“, the gauge, and the Tagebuch's kcal bar.
  - `over`: more than the goal. It shows at once, also today and on days to come.
  - `kept`: a past day whose values are on the phone, not over the goal, from **80 % of the goal** (user decision). A day with less may just not be entered completely, so it keeps the primary color.
  - Neither without a kcal goal.
- **Whole kcal count, as the app shows them** (user decision): 370,5 kcal are shown as 371, so with a goal of 370 they are 1 kcal too much. `kcalLeft()` gives the difference for the marks, the texts and the table. The 80 % is the table's rounded percentage.
- **The color is `--success-color`** of the HA theme; a bar that isn't the chosen day is paler, as before. The strip's labels say it in words: „, Ziel eingehalten“ and „, über dem Ziel“.
- **Judged by today's goal.** The app stores only the current goal, so a new goal can recolor past days. Storing the goal per day would need a table and a rule for the days so far; not worth it for a color.

## Consequences

- No change to the schema, the API or the shared files; it works offline from the phone's copy.
- Fixes BUG-093. „noch -0 kcal“ is gone too; the same for the macros stays open (BUG-103, shared `int()`).
- The macros, the text colors, the table and the week's sums are unchanged.
