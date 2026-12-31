# BUG-124 — Keyboard focus is lost when one sheet replaces another

- **Add-on:** both (shared `js/ui.js`)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, by the verification of feature 0009 at commit `9906bee` (reproduced in the browser for ⋮ → „Reste einplanen“)
- **Test cases:** none yet

## What happens
When a button in a sheet opens another sheet, the button goes with the old content and the focus falls to `<body>`. A screen reader probably doesn't announce the new sheet (not tested with one). Tab goes on into the new sheet.

## Steps to reproduce
1. In the Planer, open ⋮ of a meal with the keyboard: the focus is on the heading.
2. Go to „Reste einplanen“ and press Enter: `document.activeElement` is `BODY`.

## Expected
The focus is on the new sheet's heading, as for a newly opened one ([0058](../.docs/decisions/0058-back-gesture-and-accessibility.md)).

## Cause
`openDialog` returns at `if (d.open) return;` before it focuses the heading (`shared/app/static/js/ui.js:92`).

## Fix idea
- If the dialog is open and the focus was inside it, focus the new heading (or the `[autofocus]` field). Drawing the same sheet again must not take the focus from a field being typed in.
- Tests: `tests/test_ui.py` of both add-ons.
- Release: both (shared file).
