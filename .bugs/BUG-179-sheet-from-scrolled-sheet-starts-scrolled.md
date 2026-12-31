# BUG-179 — A sheet opened from a scrolled sheet starts scrolled, with its title out of view

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** open (confirmed in code and measured in a browser)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-124)
- **Test cases:** none yet

## What happens
A sheet that replaces another one keeps its scroll position, so the new sheet starts somewhere in the middle.

## Steps to reproduce
1. On a small window (390 x 500), open a long recipe in the Essensplaner and scroll down.
2. Tap „Einkaufsliste“: „Was brauchst du?“ opens at scrollTop 558.

## Expected
Another sheet starts at the top.

## Cause
`openDialog()` in `shared/app/static/js/ui.js` replaces the content and leaves `scrollTop` as it was.

## Fix idea
Scroll to the top when the title changes. Except for „Anderes Rezept“, whose title changes too but whose button should stay under the finger ([BUG-139](BUG-139-second-tap-hits-redrawn-button.md)). UI test in both add-ons. Release: both, patch.
