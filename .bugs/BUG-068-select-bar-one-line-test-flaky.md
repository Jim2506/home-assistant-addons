# BUG-068 — The test that the selection bar fits on one line fails now and then

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** open (confirmed in code)
- **Found:** 2026-12-28, by the verifier of feature 0002 (failed once in a full `pytest -m ui` run and once in 6 runs alone)
- **Test cases:** none yet

## What happens
`nutrition_tracker/tests/test_ui.py::test_select_bar_names_the_count_on_one_line` (added with the BUG-065 fix) fails in some runs at `assert label.evaluate(one_line)`: the label of the selection bar is measured as wider or taller than one line.

## Steps to reproduce
From `nutrition_tracker/`: `for i in 1 2 3 4 5 6; do python -m pytest -q -m ui -k test_select_bar_names_the_count_on_one_line; done`. About one run in six fails.

## Expected
The test passes every time.

## Cause
Likely, unconfirmed: the layout is measured once with a plain `assert` right after `expect(label).to_have_text(...)` (`tests/test_ui.py:296` and `:302`), with no retry. The label has `white-space: nowrap; overflow: hidden` (`app/static/css/app.css:30`) in the sticky `.bar` (`shared/app/static/css/base.css:186`); while the bar or its icon buttons haven't reached their final width, `scrollWidth > clientWidth` for a moment.

## Fix idea
Poll the check instead of measuring once: `page.wait_for_function` with the element and the same expression, or `expect.poll`. If a run still fails after polling, the bar really wraps on a 390 px phone: then it is an app bug and BUG-065 is back. Release: none for a test-only change.
