# BUG-139 — With a fast server, the second tap of a double tap hits the button that was just redrawn

- **Add-on:** Essensplaner (seen there; `once()` is shared, the Ernährungstagebuch wasn't tried)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-097 and BUG-110; the same before those fixes)
- **Test cases:** none yet

## What happens
`once()` locks a button only until the page or sheet is drawn again. If that is quicker than the second tap (100 to 300 ms later), the tap hits the new button in the same place:

- „Anderes Rezept“ in the ⋮ sheet swaps a second time, so a suggestion passes unseen.
- The cart chip „Auf der Liste“: the recipe is taken off the list, and the second tap opens „Was brauchst du?“, which covers „Rückgängig“.

## Steps to reproduce
1. No added delay on the server.
2. Double click „Anderes Rezept“ (or the cart chip of a meal on the list) with about 150 ms between the clicks.

## Expected
A double tap counts as one tap.

## Cause
`once()` in `shared/app/static/js/ui.js` works on the element. `mealMenu(p.id)` and `render()` in `meal_planner/app/static/js/views/planner.js` replace it. With 80 ms or more per request it no longer happens for the swap.

## Fix idea
Ignore a tap on the same action and arguments for about 400 ms after its last run ended with a redraw, in the shared click handling, so all buttons get it. Buttons meant to be tapped fast (plus and minus, ticks) must not be affected: only those that go through `once()`. `event.detail > 1` may not be reliable for touch. UI tests with two real clicks about 150 ms apart and no held request. Release: patch of both.
