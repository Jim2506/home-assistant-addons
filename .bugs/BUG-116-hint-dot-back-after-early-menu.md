# BUG-116 — Opening the ⋮ menu before the hints have loaded brings the dot back

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-069, shown for the times hint in a temporary browser test)
- **Test cases:** none yet

## What happens
The dot on ⋮ (Sammlungen) shows again for a hint that was already seen.

## Steps to reproduce
1. Have a recipe without times. Open and close ⋮: the dot goes.
2. Reload with `api/facts` held back (slow connection).
3. Open and close ⋮ before the answer arrives, then let it through. The dot is back.

## Expected
The dot stays away until there are more hints than were seen.

## Cause
`moreMenu()` in `meal_planner/app/static/js/views/collections.js` stores `facts.missing` and `dupes.length` as seen, also while they are still the empty start values. `showDot()` checks `facts.known` and `dupesKnown` before it does the same.

## Fix idea
Store each count in `moreMenu()` only once it is known. Test: hold `**/api/facts`, open and close the menu, release it, expect `#more-dot` to stay hidden. Check the hint of double recipes the same way. Release: Essensplaner patch.
