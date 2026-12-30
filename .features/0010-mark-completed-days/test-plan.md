# Test plan: Mark completed days in color, e.g. green when the kcal goal was kept

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

All new tests are browser tests (`-m ui`) in `nutrition_tracker/tests/test_ui.py`, section „Kept days (feature 0010)“ after `test_week_strip_and_overview`: the change is frontend only. `open_week()` sets the browser's clock (`page.clock.install`) to Wednesday 2026-12-23, 12:00, so the week always has past days, today and days to come; no test depends on the real date. `marks()` reads the state class of all four marks for one day: ring, bar in „Deine Woche“, gauge, kcal bar in the Tagebuch.

What the tests expect of the implementation: the class `kept` on `.ring`, `.chart .bar`, `.gauge .fill` and `.summary .bar-track span`. The analysis doesn't name the shared function, so it is tested through the app, not on its own.

## Cases

"Now" is the result before the implementation: **fails**, or **guard** (behaviour that already holds and must stay).

| AC | Case | Kind | Test | Now |
|---|---|---|---|---|
| AC-1, AC-2, AC-4 | goal 2.000: Monday 1.600 (exactly 80 %) and Tuesday 2.000 (exactly the goal) kept; today and tomorrow with 1.700 not; the same in strip (both tabs) and chart; the fills are `80.0 100` and `100.0 100` | UI | `test_kept_days_are_green_in_the_strip_and_the_week_chart` | fails |
| AC-1, AC-2, AC-4 | last week through the date picker: 1.592 kcal (79,6 %, table „80 %“) kept, 1.588 (79,4 %, „79 %“) not; 0 kcal, no entries and 500 kcal not; 2.400 over; 1.999,5 kept | UI | `test_kept_days_of_a_past_week_by_the_rounded_percentage` | fails |
| AC-1, AC-4, AC-5 | computed colors of all four marks follow `--success-color` when the theme changes it; a bar that isn't chosen is mixed to 55 %; past day at 75 % and today stay primary | UI | `test_kept_marks_are_drawn_in_the_themes_success_color` | fails |
| AC-5 | kept day chosen, Fett over its goal: only ring, bar and gauge (Übersicht), ring and kcal bar (Tagebuch) are `kept`; macro bars, „noch 300 kcal“, „Differenz“ and week sums keep their colors | UI | `test_only_the_marks_of_a_kept_day_change_their_color` | fails |
| AC-5, AC-2 | 1.700 kcal on a past day, today and tomorrow: gauge and kcal bar green only for the past day | UI | `test_the_gauge_and_the_diary_bar_are_green_only_for_a_kept_day` | fails |
| AC-6 | `aria-label` and `title` of all seven days in both tabs: „Montag, 21. Dezember: 1.850 kcal, Ziel eingehalten“, „… 2.400 kcal, über dem Ziel“ (past and to come), today, tomorrow and empty days unchanged | UI | `test_the_labels_of_the_week_strip_say_kept_and_over` | fails |
| AC-6 | past day with 500 kcal: label unchanged | UI | `test_the_label_of_a_past_day_below_80_percent_is_unchanged` | guard |
| AC-3 | 2.400 kcal on a past day, today and tomorrow: red in all four marks | UI | `test_a_day_over_the_goal_is_red_in_all_marks` | guard |
| AC-2, AC-6 | no kcal goal: grey rings, plain bars, no `kept`, plain label | UI | `test_without_a_kcal_goal_no_day_is_marked_as_kept` | guard |
| AC-7 | goal 370 with 370,3 kcal: all four kept, none red | UI | `test_all_marks_agree_on_a_past_day[370-370.3-kept]` | fails |
| AC-7 | goal 370 with 370,7 kcal: all four red | UI | `test_all_marks_agree_on_a_past_day[370-370.7-over]` | guard |
| AC-7 | goal 2.000 with 1.600 kcal: all four kept | UI | `test_all_marks_agree_on_a_past_day[2000-1600-kept]` | fails |
| AC-7 | goal 2.000 with 1.580 kcal: none kept | UI | `test_all_marks_agree_on_a_past_day[2000-1580-]` | guard |
| AC-7 | goal 370 with 370,5 kcal: the same state in all four (which one is open, see below) | UI | `test_all_marks_agree_on_a_day_half_a_kcal_over_the_goal` | fails |
| AC-3, AC-7 | today, goal 370 with 370,3 kcal: red in no mark | UI | `test_all_marks_agree_on_today_just_over_the_goal` | fails |
| AC-1, AC-2, AC-6 | offline: a day not on the phone stays dashed with its label; deleting an entry (not sent yet) turns a past day from red to green, with its label | UI | `test_offline_kept_days_follow_the_phones_copy_and_its_waiting_changes` | fails |
| AC-1, AC-2, AC-4 | page left open past midnight: today turns green once it is yesterday, without a reload | UI | `test_today_turns_green_at_midnight_in_an_open_page` | fails |
| AC-1, AC-3, AC-4 | goal changed from 2.000 to 1.500 in the Profil: 1.700 turns from kept to over, 1.300 from plain to kept | UI | `test_a_new_kcal_goal_judges_past_days_again` | fails |

Already covered by existing tests: days not on the phone, dashed in strip and chart (`test_offline_days_not_on_the_phone_are_marked_in_the_chart_and_the_strip`); a red ring and „240 kcal zu viel“ (`test_week_strip_and_overview`); no hard-coded colors in the CSS (`test_frontend.py`).

Not applicable: migration, backup, per-person isolation (no stored data or route changes; the marks come from the person's own copy), the other add-on, error texts.

Open point: at exactly x,5 kcal over the goal „the difference rounded to whole kcal“ depends on the direction. `Math.round(goal - kcal)` (gauge, Tagebuch) gives 0, `Math.round(kcal - goal)` (table) gives 1. AC-7 doesn't say which counts, so the test only asks that the four marks agree. A choice that also matches the texts and the table is better.

Count per AC (cases touching it): AC-1 6, AC-2 6, AC-3 3, AC-4 5, AC-5 3, AC-6 4, AC-7 6. 15 test functions, 18 cases.

## Existing tests changed

None.

## Manual checks

- Colors in real HA themes (light, dark, custom, green primary color), the paler bars, green next to Kohlenhydrate, and the screen reader: NT-OVW-026 (new) in [.tests/ernaehrungstagebuch/07-overview.md](../../.tests/ernaehrungstagebuch/07-overview.md).
- NT-OVW-003, 011, 016 and 022 there are updated to the new colors and labels.

## Expected failures before the implementation

```
nutrition_tracker, pytest -q -m ui: 13 failed, 132 passed
test_kept_days_are_green_in_the_strip_and_the_week_chart             rings ['', '', …] != ['kept', 'kept', …]
test_kept_days_of_a_past_week_by_the_rounded_percentage              rings: Monday '' != 'kept'
test_kept_marks_are_drawn_in_the_themes_success_color                ring stroke is the primary color rgb(3, 169, 244), not --success-color
test_only_the_marks_of_a_kept_day_change_their_color                 .gauge .fill has no class kept
test_the_gauge_and_the_diary_bar_are_green_only_for_a_kept_day       all four '' != 'kept'
test_the_labels_of_the_week_strip_say_kept_and_over                  „… 1.850 kcal“ without „, Ziel eingehalten“
test_all_marks_agree_on_a_past_day[370-370.3-kept]                   ring and bar 'over', gauge and diary '' (BUG-093)
test_all_marks_agree_on_a_past_day[2000-1600-kept]                   all four '' != 'kept'
test_all_marks_agree_on_a_day_half_a_kcal_over_the_goal              ring and bar 'over', gauge and diary ''
test_all_marks_agree_on_today_just_over_the_goal                     ring and bar 'over' != ''
test_offline_kept_days_follow_the_phones_copy_and_its_waiting_changes  Tuesday '' != 'kept' after the offline delete
test_today_turns_green_at_midnight_in_an_open_page                   Wednesday's ring has no class kept after midnight
test_a_new_kcal_goal_judges_past_days_again                          ['', ''] != ['kept', '']
```

The 5 guards pass (3 tests and 2 parametrised cases). The tests were also checked against a throwaway prototype outside the repository: all 18 cases pass there.

Existing tests: `pytest -q` 463 passed (not affected: only `-m ui` tests are new); `-m ui`: all existing ones passed. `ruff check .`: clean.
