# Verification: Mark completed days in color, e.g. green when the kcal goal was kept

**Result: passed** (2026-12-30, at `f3242f4`)

One browser test unrelated to this feature failed in the full run. It is flaky and fails at the same rate on the base commit (see Runs).

## Acceptance criteria

Code paths are under `nutrition_tracker/app/static/`, tests are in `nutrition_tracker/tests/test_ui.py`.

| AC | Result | Tests (all pass) | Code |
|---|---|---|---|
| AC-1 | met | `test_kept_days_are_green_in_the_strip_and_the_week_chart` (80 % and exactly the goal, fill `80.0 100`), `test_kept_days_of_a_past_week_by_the_rounded_percentage`, `test_kept_marks_are_drawn_in_the_themes_success_color` | `js/week.js:47-51, 57-65`, `css/app.css:66` |
| AC-2 | met | the first two above, `test_without_a_kcal_goal_no_day_is_marked_as_kept`, `test_offline_kept_days_follow_the_phones_copy_and_its_waiting_changes`, `test_today_turns_green_at_midnight_in_an_open_page` | `js/week.js:48, 50, 58-60` |
| AC-3 | met | `test_a_day_over_the_goal_is_red_in_all_marks` (past, today, to come), `test_a_new_kcal_goal_judges_past_days_again` | `js/week.js:49` |
| AC-4 | met | `test_kept_days_are_green_in_the_strip_and_the_week_chart`, `test_kept_marks_are_drawn_in_the_themes_success_color` (also the 55 % mix) | `js/views/overview.js:79`, `css/app.css:102-103` |
| AC-5 | met | `test_only_the_marks_of_a_kept_day_change_their_color`, `test_the_gauge_and_the_diary_bar_are_green_only_for_a_kept_day` | `js/views/overview.js:24, 43`, `js/views/diary.js:33, 47`, `css/app.css:11, 77` |
| AC-6 | met | `test_the_labels_of_the_week_strip_say_kept_and_over`, `test_the_label_of_a_past_day_below_80_percent_is_unchanged` | `js/week.js:52, 71-73` |
| AC-7 | met | `test_all_marks_agree_on_a_past_day` (4 cases), `test_all_marks_agree_on_a_day_half_a_kcal_over_the_goal`, `test_all_marks_agree_on_today_just_over_the_goal`, `test_texts_and_table_say_what_the_marks_show_near_the_goal` | `js/week.js:41-51`, used by all four marks, both texts and the table (`overview.js:37, 96`, `diary.js:32`) |

Checks of the tests themselves, in scratch copies outside the repository:

- On the base code, the new tests fail as the test plan says (13 of the QA cases, plus the two added ones); the 5 guards pass.
- Eight of nine deliberate mistakes in the code are caught: limit 79 or 81, today counted as past, the old rounding, no color for the bars or the Tagebuch, no label, unrounded comparison in the chart.
- Not caught: leaving out the "on the phone" check in `goalMark()` (`week.js:50`). It only matters for the Tagebuch's kcal bar of a day not on the phone with an unsent entry. The code is right there (checked by calling `goalMark()`); only a test is missing.

Seen in the app with a kept day chosen: Übersicht in light and Tagebuch in dark mode show the marks as described. Real Home Assistant themes and a screen reader stay manual (NT-OVW-026).

## Tests since QA

No QA test and no older test in `test_ui.py` was changed. Added since: `test_texts_and_table_say_what_the_marks_show_near_the_goal`. `test_screenshots.py` only gets one more sample entry on some days; it has no assertion that got weaker, and all 6 screenshot tests pass.

## Runs

```
nutrition_tracker:  pytest -q        463 passed, 153 deselected in 46.80s
                    pytest -q -m ui  146 passed, 1 failed (4 parallel parts: 37 passed / 37 passed / 1 failed, 36 passed / 36 passed)
meal_planner:       not run: the change doesn't touch it or shared/
root:               python -m ruff check .              All checks passed!
                    python tools/sync_shared.py --check 29 shared files, the same in both add-ons
```

The failure is `test_short_right_and_vertical_drags_delete_and_open_nothing` (`assert '' == 'pan-y'`, feature 0003). Repeated on its own it failed 1 of 5 times, and in a second loop 1 of 12 times with this feature and 1 of 12 times on the base commit. Not caused by this change; reported as a new bug.

## Release checklist

- [x] `Changelog-Feature(nutrition_tracker)` and `Changelog-Fix(nutrition_tracker)` in `8100fc0`, both true; `version` and `CHANGELOG.md` untouched
- [x] Shared files: none changed, copies in sync
- [x] Migration: not needed, no schema change
- [x] German UI texts; no new request fields or options
- [x] Frontend conventions (theme colors only, `html` tag, no new handlers or URLs)
- [x] Decision record 0101 linked in `.docs/README.md` and to the feature folder; `DOCS.md` updated; `architecture.md` needs no change; no backlog item

## Beyond the criteria

- Everything the analysis promised under "Where it fits" is there; macro bars, week sums and HA sensors are unchanged.
- `kcalLeft()` rounds goal and kcal separately (user decision at Gate B). At exactly half a kcal over the goal the app now says „1 kcal zu viel“, while the HA sensor `kcal_uebrig` says 0, because Python rounds halves to even.
- Fixes BUG-093 and the kcal part of BUG-103. BUG-103's own text still describes the kcal lines as wrong and could be shortened to the macro lines.
- Wording in decision 0101, Context: "whether it was over, still running or hardly filled in" means "finished", but reads as "over the goal".
- Security: no route, no stored data and no per-person logic touched.
