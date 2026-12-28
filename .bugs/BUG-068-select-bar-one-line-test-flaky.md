# BUG-068 — UI test `test_select_bar_names_the_count_on_one_line` failed once in a full run

- **Add-on:** Ernährungstagebuch (tests)
- **Severity:** low
- **Status:** fixed (tests; /bugfix, 2026-12-28: the one-line check waits instead of measuring once)
- **Found:** 2026-12-28, during `/bugfix` (the fixer of BUG-057, in a full `pytest -m ui` run while other agents ran suites in parallel)
- **Test cases:** none (the test belongs to BUG-065)

## What happens
`nutrition_tracker/tests/test_ui.py::test_select_bar_names_the_count_on_one_line` (added for BUG-065) failed once in a full `-m ui` run and passed 3 of 3 runs alone. The failing assertion wasn't captured.

## Steps to reproduce
Run the full `python -m pytest -q -m ui` in `nutrition_tracker/` several times, ideally under load, with `--tb=long`.

## Expected
It passes every time.

## Cause
Not confirmed. The two one-line checks are single synchronous evaluations, not retried:
```python
one_line = "el => el.scrollHeight <= parseFloat(getComputedStyle(el).lineHeight) * 1.5 && el.scrollWidth <= el.clientWidth"
assert label.evaluate(one_line)
```
Under load they may measure before layout settles, or while a background redraw replaces the bar.

## Fix idea
Capture the failure first (loop under load). If it is the measurement, retry it (`page.wait_for_function` with the element, or poll until true within the default timeout) instead of one `evaluate`. If the bar really wraps at times (e.g. a font not loaded yet), that is an app bug: fix the CSS. Release: none for a test-only change. Can be handled together with BUG-055.
