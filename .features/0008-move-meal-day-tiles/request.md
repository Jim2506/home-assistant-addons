# 0008: Moving a planned meal: tap the day instead of a long dropdown

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-30
- **Branch:** feature/0008-move-meal-day-tiles
- **Worktree:** ../home-assistant-addon-meal-0008
- **Base commit:** 4616df0
- **QA commit:** 6564738
- **Decision record:** [0102](../../.docs/decisions/0102-move-a-meal-by-tiles.md)

## Request

From user feedback on 2026-12-30 at commit `b02b0a3` (Essensplaner 0.43.2, Ernährungstagebuch 0.18.1).

> Replanning, day selection as a dropdown

German original: „umplanen, Tagesauswahl als dropdown“

The wording was ambiguous, so the user was asked what is meant; the answer is under "Decisions by the user".

**What the app does today.** A meal's ⋮ in the Planer opens a dialog whose „Tag“ field is a `<select>` with 28 days, from a week before the shown week to the end of the second week after it, each written out in full ("Mittwoch, 30. Dezember"): `mealMenu` in `meal_planner/app/static/js/views/planner.js:220-241`. „Speichern“ sends it with `PUT api/plan/{id}`. „Einplanen“ shows days differently: 14 tiles in two rows of seven (weekday and date), several of which can be ticked (`planForm` in `meal_planner/app/static/js/plan-form.js:38-41`, `.daypick` in `meal_planner/app/static/css/app.css:122-132`). So the same choice looks and works differently in the two dialogs.

**Points for the analysis:**
- Moving takes one day, „Einplanen“ several, so the tiles would need a single choice here.
- The dropdown also reaches days before today and further ahead; the tiles in „Einplanen“ start at the tapped day (or today) and cover 14 days.
- Reste-Tage can't move before their cook day, nor a cook day after its Reste-Tage (409 from `change_entry`, `meal_planner/app/plan.py:118-128`).
- The dialog already holds servings, „Mahlzeit“, the freezer chips and „Anderes Rezept“, so height on a phone matters.
- Entries without recipe use the same dialog.

**Who gains:** everyone who moves a meal on the phone, where a list of 28 long entries has to be scrolled for what is mostly a shift by a day or two.

**Related:** decisions [0028](../../.docs/decisions/0028-multi-day-planning.md) (the move dialog and the day tiles), [0076](../../.docs/decisions/0076-shared-ui-and-recipe-editor.md) (the same thing looks and works the same). Feature [0009](../0009-plan-leftovers-afterwards/) concerns the same ⋮ dialog.

## Decisions by the user

2026-12-30, asked while filing: the long dropdown is what bothers when replanning; the days should be tappable directly, as in „Einplanen“.

2026-12-30, approved as the analysis proposed, criteria AC-1 to AC-7 unchanged:

1. Days outside the two shown weeks stay reachable, through the calendar beside the tiles.
2. Feature 0009 is implemented first; 0008 is built on top of it with the same tile function.

## Log

- 2026-12-30: proposed from user feedback.
- 2026-12-30: branch created from main at 4616df0, analysis started.
- 2026-12-30: analysed (feature-analyst); recommendation: go, 14 single-choice tiles plus a calendar. Bugs filed along the way: BUG-097, BUG-098.
- 2026-12-30: approved by the user with the proposed defaults.
- 2026-12-30: tests written (feature-qa), commit 6564738; only the new tests fail.
- 2026-12-30: test plan approved by the user; implementation starts on top of 0009 once that is verified.
- 2026-12-30: implemented on top of 0009, commit 355d5b1; verification started.
- 2026-12-30: verified (feature-verifier), all criteria met. Bug filed from the verification: BUG-126.
