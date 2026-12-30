# BUG-094 — The manual scenario NT-OVW-025 still describes a fixed bug as open

- **Add-on:** Ernährungstagebuch (test cases)
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-30, during the analysis of feature 0010 at commit `4616df0` (read in the code, not reproduced in the app)
- **Test cases:** NT-OVW-025 (in .tests/ernaehrungstagebuch/07-overview.md)

## What happens
The note of NT-OVW-025 says Übersicht shows 0 kcal without a notice for a day that isn't on the phone. BUG-019 fixed that in 0.15.5.

## Steps to reproduce
1. Read NT-OVW-025 next to `nutrition_tracker/app/static/js/views/overview.js:14`.

## Expected
The scenario expects the notice in Übersicht too and has no note about a bug.

## Cause
`.tests/ernaehrungstagebuch/07-overview.md:304-305` wasn't updated with the fix; `overview.js:14` keeps the result of `loadWeek()` (`const have = await loadWeek(state.day)`) and shows `dayMissing(have)`.

## Fix idea
- Remove the note and state the notice as the expected result, together with [BUG-076](BUG-076-stale-profile-test-scenarios.md).
- Tests: none (test cases only).
- Release: none.
