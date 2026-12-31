# BUG-177 — A refused change is covered by the toast of „Liste leeren“ or „Von der Liste nehmen“

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (confirmed in code)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-108)
- **Test cases:** none yet

## What happens
When a waiting change is refused („Nicht gespeichert …“) right before the list is emptied or a recipe is taken off it, the removal's toast replaces the message at once. Nobody sees that the change was lost.

## Steps to reproduce
1. Offline, make a change on the shopping list that the server will refuse.
2. Go online and tap „Liste leeren“ right away.

## Expected
Both messages are shown, one after the other, as [BUG-121](BUG-121-older-refusal-covered-by-new-success.md) does it in the Ernährungstagebuch.

## Cause
`list.onDropped` and `removeWithUndo()` in `meal_planner/app/static/js/views/shopping.js` both call `toast()`, and a new toast replaces the old one.

## Fix idea
Once BUG-121 is merged, wait with `toastGone()` from the shared `ui.js` as the Ernährungstagebuch does. UI test. Release: Essensplaner patch.
