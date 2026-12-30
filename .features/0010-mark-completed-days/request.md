# 0010: Mark completed days in color, e.g. green when the kcal goal was kept

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-30
- **Branch:** feature/0010-mark-completed-days
- **Worktree:** ../home-assistant-addon-meal-0010
- **Base commit:** 4616df0
- **QA commit:** b58bfa9
- **Decision record:** [0101](../../.docs/decisions/0101-mark-kept-days.md)

## Request

From user feedback on 2026-12-30 at commit `b02b0a3` (Essensplaner 0.43.2, Ernährungstagebuch 0.18.1).

> Mark completed days in color, for example green if the kcal were kept

German original: „abgeschlossene Tage farblich markieren, zum Beispiel grün wenn kcal eingehalten worden sind“

**What the app does today.** The week strip on top of „Übersicht“ and „Tagebuch“ has a ring per day for the share of the kcal goal (`ring` and `weekStrip`, `nutrition_tracker/app/static/js/week.js:43-63`): the primary color up to the goal, red above it, full and grey without a goal, dashed when the day isn't on the phone (`nutrition_tracker/app/static/css/app.css:60-66`). A past day within the goal therefore looks just like today half way through; only going over has its own color. The bars of „Deine Woche“ work the same way (`weekChart`, `nutrition_tracker/app/static/js/views/overview.js:73-83`). The app has no notion of a completed day: there is no such state in the data, only days before today.

**Points for the analysis:**
- **When is a day completed:** every day before today, or one the person closes themselves? The second needs a new stored state, also offline.
- **What counts as kept:** at or below the goal, or within a range around it? A day with only a breakfast entered is far below the goal and would turn green too. Days without entries should not count as kept.
- **Goals:** only the current goals are stored (`profiles`), and `weekData` (`nutrition_tracker/app/static/js/store.js:250-260`) uses them for every week, so changing a goal would recolor past days, as it does with red today.
- **Where:** the week strip only, or the bars and the table of „Deine Woche“ as well.
- **Color:** `--success-color` is a theme variable, but in the Übersicht it already stands for Kohlenhydrate (`css/app.css:83`). Color alone doesn't reach everyone: the day's `aria-label` gives only the kcal, not whether the goal was kept.

**Who gains:** everyone with a kcal goal: the week shows at a glance which days went well, not only which didn't.

**Related:** decisions [0039](../../.docs/decisions/0039-tracker-overview-and-own-recipes.md) (week strip and its colors), [0041](../../.docs/decisions/0041-tracker-offline.md) (days on the phone), [0019](../../.docs/decisions/0019-visual-system.md) (colors only via theme variables). „Übersicht und Woche“ in `nutrition_tracker/DOCS.md` explains the ring.

## Decisions by the user

2026-12-30, scope as the analysis proposed, with one change to the rule:

1. A past day counts as kept only from **80 % of the kcal goal** up to the goal (the analysis had proposed any day with entries). Below 80 % it keeps today's color and label.
2. All four marks turn green: week strip ring, bars of „Deine Woche“, gauge, the Tagebuch's kcal bar.

## Log

- 2026-12-30: proposed from user feedback.
- 2026-12-30: branch created from main at 4616df0, analysis started.
- 2026-12-30: analysed (feature-analyst); recommendation: go, a fourth state of the existing marks. Bugs filed along the way: BUG-093, BUG-094.
- 2026-12-30: approved by the user; kept only from 80 % of the goal, criteria AC-1, AC-2, AC-6 and AC-7 adapted.
- 2026-12-30: tests written (feature-qa), commit b58bfa9; only the new tests fail.
- 2026-12-30: test plan approved by the user (half a kcal over the goal counts as 1 kcal too much, as the table shows it), implementation started.
- 2026-12-30: implemented, commit 8100fc0; verification started.
- 2026-12-30: verified (feature-verifier), all criteria met. Added afterwards: a test for a day not on the phone (the one gap the verifier found). Bugs filed from the verification: BUG-127, BUG-128, BUG-129; the flaky swipe test is BUG-113 on bugfix/2026-12-30.
