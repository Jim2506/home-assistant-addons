# BUG-160 — A shopping list change just sent is shown as undone until the list is fetched again

- **Add-on:** Essensplaner
- **Severity:** medium (raised on 2026-12-31: it also loses items without undo)
- **Status:** open (seen in a browser trace for a tick; the other cases read in the code)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-108)
- **Test cases:** none yet

## What happens
When the list is drawn again between the server's answer to a tick and the next `GET api/shopping`, the ticked item jumps back to its category unticked and then returns to „Erledigt“. From the code, not tried: an added item vanishes for that moment in the same way, and when the connection drops right then, the old state stays until it is back.

It also loses data on a slow connection: „Erledigte entfernen“ in that moment removes „Kaffee“ on the server, but the app doesn't count it, and „Rückgängig“ doesn't bring it back (the verifier of BUG-108: 5 of 44 timings with 600 or 1000 ms round trip). An item just unticked is counted, and the undo ticks it again.

## Steps to reproduce
On a slow connection, tick „Kaffee“. Once it is under „Erledigt“, make another change (tick „Sahne“ or tap „Erledigte entfernen“) before the list request is answered.

## Expected
„Kaffee“ stays ticked.

## Cause
`finish` in `meal_planner/app/static/js/shopping-store.js` takes the change off the queue, but the cached list only has it once `fetchList` has answered. `current()` is the cached list plus the queue, so the change is missing in between.

## Fix idea
Apply a sent change to the cached list in `finish`, or keep sent changes applied in `current()` until the next fetched list. `tickedItems()` in `views/shopping.js` (BUG-108) could then become simpler. UI test with a held `GET api/shopping`. Release: Essensplaner patch.
