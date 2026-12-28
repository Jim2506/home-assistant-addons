# BUG-064 — In cooking mode, the open ingredient list is cut off and cannot be scrolled when the step is long

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.43.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-28, feedback from use on a phone (screenshot: step 2 of 6 of „Hollandaise Kartoffel-Hähnchen Auflauf“, „Zutaten für 3 Portionen“ open, only the first row „1 Stk. Zwiebel gewürfelt“ visible)
- **Test cases:** none yet

## What happens
In the Kochmodus, a step of several lines (24 px type) fills most of the screen. When „Zutaten für N Portionen“ is opened, the list gets only the height that is left between the step and the buttons. It shows one row and cuts the rest off, and neither the list nor the sheet scrolls, so the ingredients can't be read.

## Steps to reproduce
1. On a phone (390 px wide), open a recipe whose step text is long (five or more lines at 24 px), start the Kochmodus.
2. Open „Zutaten für 3 Portionen“.
3. Only the first ingredient shows, cut off at the bottom; swiping up doesn't scroll.

## Expected
The whole list shows, and the sheet scrolls (the buttons stay at the bottom, as `.actions.sticky` does elsewhere).

## Cause
`meal_planner/app/static/css/app.css:135` makes `#dlg.cooking[open]` a full-height flex column (`height: 100%; display: flex; flex-direction: column`). The ingredient list is `<details class="list cook-ing">` (`js/views/cook.js:288`), and `.list` has `overflow: hidden` (`css/base.css:160`). A flex item with an overflow other than visible may shrink below its content (its automatic minimum height is 0), so the `details` shrinks to the space left and clips its rows. The sheet itself never overflows, so it doesn't scroll either.

## Fix idea
`.list.cook-ing { flex-shrink: 0; }` (or `flex: none`) in `app.css`, so the sheet grows past the screen and scrolls with its own `overflow: auto`; check that `.actions.sticky` stays at the bottom and the step's `flex: 1` still pushes the buttons down for short steps. UI test in `meal_planner/tests/test_ui.py`: a recipe with a long step at a 390 × 844 viewport, open the list, the last ingredient can be scrolled into view and its box isn't clipped by the list. Release: Essensplaner patch.
