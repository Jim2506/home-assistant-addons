# BUG-113 — The UI test of short and vertical drags sometimes reads an empty `touchAction`

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (failure seen; cause not proven)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-075, 1 full run and 1 of 6 runs with the unchanged `store.js`)
- **Test cases:** none yet

## What happens
`nutrition_tracker/tests/test_ui.py::test_short_right_and_vertical_drags_delete_and_open_nothing` fails at its first assert: `assert '' == 'pan-y'`.

## Steps to reproduce
From `nutrition_tracker/`, repeat `python -m pytest -q -m ui tests/test_ui.py -k short_right_and_vertical` while other suites run.

## Expected
The test passes every time.

## Cause
Not proven. The assert reads `getComputedStyle(el).touchAction` of the first row once, without waiting. Probably a redraw replaces `#app` in between: a detached element has an empty computed style.

## Fix idea
`expect(page.locator(ENTRY).first).to_have_css("touch-action", "pan-y")`, which tries again on a new element. No release (test only).
