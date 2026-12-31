# BUG-108 — „Rückgängig“ after „Erledigte entfernen“ can undo the wrong thing

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, while writing the tests of feature 0008; reproduced in Edge on the code of commit `4616df0`
- **Test cases:** none yet

## What happens
A tick made just before „Erledigte entfernen“ is only sent 0,6 s later and then shows its own toast, which replaces the one of the clearing. „Rückgängig“ unticks that item, and the cleared items can't be brought back.

## Steps to reproduce
1. Einkaufsliste with „Kaffee“ ticked and „Sahne“ open.
2. Tick „Sahne“, then tap „Erledigte entfernen“ within 0,6 s.
3. The toast changes from „1 Artikel entfernt“ to „„Sahne“ abgehakt“.
4. „Rückgängig“: the list holds only „Sahne“, unticked; „Kaffee“ is gone.

## Expected
The undo brings back what was cleared.

## Cause
`meal_planner/app/static/js/views/shopping.js:218` (`on('clearChecked')`) doesn't send the waiting ticks first. `checkNow` (`:180`) runs after `CHECK_DELAY_MS = 600` from its timer (`:193`) and calls `toast()` again.

## Fix idea
- Call `flushChecks()` (`shopping.js:199`) at the start of `clearChecked`, so the tick is sent (and its toast shown) before. Check „Liste leeren“ and „Von der Liste nehmen“ for the same problem.
- Very likely also why `test_removals_from_the_list_can_be_undone` fails now and then (3 of 7 small runs). Related: BUG-011, which covers only ticks.
- Tests: `tests/test_ui.py`, tick and clear within 0,6 s, then the undo restores the cleared items.
- Release: Essensplaner.
