# Analysis: Mark completed days in color, e.g. green when the kcal goal was kept

Paths without a folder are under `nutrition_tracker/app/static/`. Line numbers are at base commit 4616df0.

## Need

A person with a kcal goal wants to see at a glance which days went well. It matters every time they open Übersicht or Tagebuch, since both show the week strip.

Partly covered today: a day over the goal is red, and the table of „Deine Woche“ gives the difference per day. But a past day within the goal has the same primary color as today half way through, so "finished and kept" doesn't show.

No decision or backlog entry rules it out. Decision 0039 set today's colors (primary, red when over, grey without a goal); this adds one state to them.

## Where it fits

Only the Ernährungstagebuch. The Essensplaner shows planned kcal per day (0066) but has no goals, so there is nothing to match there.

No new screen, button or setting. The color is a fourth state of the marks that already turn red. Every place that shows a day against the kcal goal:

| Place | Today | Proposal |
|---|---|---|
| Week strip ring, Übersicht and Tagebuch (`js/week.js:43-50`) | primary / red | **green when kept**; the main place, and it covers both tabs |
| Bars of „Deine Woche“ (`js/views/overview.js:80`) | primary / red | **green when kept**; same seven days, so the same colors |
| Gauge „Dein Tag“ (`overview.js:44`) | primary / red | **green when kept**, only when a past day is chosen |
| kcal bar in the Tagebuch (`js/views/diary.js:46`) | primary / red | **green when kept**, only when a past day is chosen |
| Texts „noch … kcal“ / „… kcal zu viel“ (`overview.js:48`, `diary.js:45`) | plain / red | unchanged |
| Table, column „Differenz“ (`overview.js:101`) | plain / red | unchanged: the sign already says it |
| Week sums (`overview.js:110-116`) | red when too much | unchanged: they are about the week, not a day |
| Macro bars and the kcal split (`overview.js:51-69`) | own colors | unchanged: green is Kohlenhydrate there |
| HA sensors (`app/ha_sensors.py:61-71`) | today only | unchanged: today is never completed |

Why the gauge and the kcal bar follow: red already shows in all four marks together. If only the strip turned green, choosing yesterday would show a green ring directly above a blue gauge for the same number.

Why no green text: the default `--success-color` (`#43a047`, `css/base.css:18`) has a contrast of only about 3.3:1 on a white card. That is enough for a ring or bar, but too little for small text.

Example (goal 2.100, today Wednesday):

```
 Mo      Di      Mi      Do ...
(21)    (22)    [23]    (24)
green   red     blue    empty
 88 %   full    58 %
```

- The fill keeps showing the share. A day with only a breakfast is below 80 % of the goal and keeps the primary color.
- Label and tooltip of a day (`week.js:56`): „Montag, 21. Dezember: 1.850 kcal, Ziel eingehalten“, „Dienstag, 22. Dezember: 2.400 kcal, über dem Ziel“. Today below the goal keeps „…: 1.223 kcal“.
- Color isn't the only sign: an over-goal ring is full, today is marked in the strip, the label says it, and the table has the sign.

**The green of Kohlenhydrate:** the gauge would be green above the green Kohlenhydrate bar when a past kept day is chosen. The same closeness exists today between the primary-colored gauge and the Eiweiß bar in `--info-color`. The macro bars have their own labels, so this is acceptable. `--success-color` also already means "target" in the Bericht (`css/app.css:127-128`).

## Architecture

Frontend only. The views compute days on the phone (`js/store.js:236-260`), so it works offline and includes changes not sent yet. No route, service, schema, sensor, link or Claude change.

- `js/week.js`: one exported function decides a day's state for all four marks. It takes a day of `weekData()` and the goal, and returns `missing`, `nogoal`, `over`, `kept` or nothing. `ring()` and the label in `weekStrip` use it.
- `js/views/overview.js`: `gauge` and `weekChart` use it. The gauge gets the chosen day from `week.days`.
- `js/views/diary.js:46`: the kcal bar uses it the same way.
- `css/app.css:64, 74, 85, 97-99`: a `kept` rule next to each `over` rule, in `var(--success-color)`. A bar that isn't chosen is mixed to 55 % like the primary one. `js/theme.js:11` already copies that variable from HA's theme.

**The rule.** A day is *kept* when all of these hold:

1. a kcal goal is set;
2. the day is before today;
3. the day is on the phone (not `unknownDay`, `week.js:36`);
4. it reaches at least 80 % of the goal, by the rounded percentage the table of „Deine Woche“ shows (user's decision, 2026-12-30);
5. it is not over the goal.

*Over* applies as today: at once, also today and on days to come.

**One definition of "over".** The strip and chart compare unrounded values (`week.js:45`, `overview.js:80`), while gauge, texts and table round the difference first (`overview.js:38, 97`, `diary.js:32`). With goal 370 and 370,3 kcal the ring is red while the gauge is blue and says „noch 0 kcal“. The shared function has to use the rounded difference, or a day could be red in one mark and green in the next. This also fixes that existing bug.

**Day change:** `js/app.js:52-59` already redraws an app left open past midnight, so yesterday turns green without a reload.

### Data and upgrade

No table, column, migration or backup change. After the update, past weeks show the marking at once.

Goals aren't stored per day, so past days are judged by the current goal, as red, „Differenz“ and % are today (manual case NT-OVW-022). Changing the goal can turn a green day red.

## Options considered

1. **Every day before today is completed; kept = not over the goal** (chosen, with the lower limit of option 3 added by the user). No extra step for the person, works for past weeks and offline, and matches "over is red".
2. **The person closes a day** („Tag abschließen“). This would show whether the diary is complete. It needs a new table, route, offline queue entry, backup field and button, plus a daily tap; a forgotten tap leaves the day unmarked. Too much for a color.
3. **A range around the goal**, e.g. green only from 80 to 100 %. This avoids green for a day with only a breakfast, but the limit is arbitrary and depends on whether the goal is a maximum or a target. The user chose this with 80 % (question 1).
4. **Week strip only.** Smallest change, but the same day would have two colors on one screen.

Left out on purpose:

- goals per day in the past (needs a goal history);
- a count such as „4 von 6 Tagen eingehalten“, streaks, or a setting for the colors;
- marking macro goals;
- a visible legend (the label, tooltip and `DOCS.md` explain it);
- special handling of parked barcodes: they count once their values are known, as in all sums today.

## Acceptance criteria

"Kept day" below means: before today, on the phone, at least 80 % of the kcal goal (rounded to whole percent, as the table shows it) and not over it.

- **AC-1** In Übersicht and Tagebuch, the week strip ring of a kept day is drawn in `--success-color` (class `kept`), and its fill still shows the share of the goal. A day exactly at the goal and a day at exactly 80 % are kept.
- **AC-2** These days are not marked as kept: today and days to come (primary color up to the goal), past days below 80 % of the goal, which includes days without entries or with 0 kcal (primary color, as before), any day when no kcal goal is set (grey as before), and days not on the phone (dashed as before).
- **AC-3** A day over the goal stays red in all marks, whether past, today or to come.
- **AC-4** In „Deine Woche“, the bar of a kept day is drawn in the success color, with the same days marked as in the strip.
- **AC-5** With a kept day chosen, the gauge in Übersicht and the kcal bar in the Tagebuch are drawn in the success color. Macro bars, texts, table and week sums keep their colors.
- **AC-6** The `aria-label` and `title` of a day in the strip end with „, Ziel eingehalten“ for a kept day and „, über dem Ziel“ for a day over the goal. All other labels are unchanged, also that of a past day below 80 %.
- **AC-7** All marks agree on "over", using the difference rounded to whole kcal: with goal 370 and 370,3 kcal on a past day, ring, bar and gauge are all green and none is red. They also agree on the lower limit: with goal 2.000, 1.600 kcal is kept in all of them and 1.580 kcal (79 %) in none.

Notes for QA: on a Monday the current week has no past day, so use last week through the date picker. `test_week_strip_and_overview` and NT-OVW-003, 011 and 016 in `.tests/ernaehrungstagebuch/07-overview.md` cover the area; the last three need updating.

## Release

- Ernährungstagebuch: feature; shared files changed: no.
- Docs: decision record yes (extends 0039: the rule and where green applies). `DOCS.md` yes, „Übersicht und Woche“ (line 35 explains only red; line 38 the bars). `architecture.md` no. Backlog item: none.
- Screenshots: `tracker-overview.png` and `tracker-diary.png` show the strip with past days and should be regenerated.

## Risks

- **A half-entered day looks good.** Settled by the 80 % limit; a day with most meals entered can still pass it.
- **Themes.** In an HA theme whose primary color is green, kept and not yet completed look alike. The labels and the table still tell them apart.
- **Recoloring after a goal change.** Existing behaviour, now more visible; to be said in `DOCS.md`.
- **Security, data loss, cost, performance:** none; seven comparisons per redraw.
- **Merge conflicts** with the `/bugfix` run of 2026-12-30, as of this analysis:
  - `js/views/diary.js`: `fix/BUG-080` changes `selectedText` (line 117), far from line 46, so no textual conflict expected.
  - `tests/test_ui.py`: `fix/BUG-067` and `fix/BUG-080` add tests; a conflict is possible if tests are added at the same place.
  - `js/store.js`: `fix/BUG-067` changes it; this feature doesn't need to.
  - `week.js`, `overview.js`, `css/app.css`: not touched by the run's committed changes.
  - Features 0008 and 0009 are Essensplaner only; just the index `.features/README.md` overlaps.

## Open questions

Answered by the user on 2026-12-30: question 1 with a lower limit of 80 % of the goal, question 2 with the default (all four marks).

1. Should a past day far below the goal, e.g. with only a breakfast entered, be green too? Proposed default: yes, every past day with entries that isn't over the goal; the short arc shows how little was entered. Alternative: green only from a lower limit, e.g. 50 % of the goal, and below that the color stays as today.
2. Should the gauge and the Tagebuch's kcal bar turn green too when a past day is chosen, or only the week strip and the week's bars? Proposed default: all four, as with red.

## Recommendation

**go**: a small, frontend-only change that completes the colors the app already has. It needs no stored data and works offline and for past weeks. It also puts the "over the goal" rule, now written in several places with two roundings, into one function.
