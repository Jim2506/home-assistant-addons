# BUG-169 — With the phone's storage full, the last changes to the shopping list can end up wrong when the page is left

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** rare case, accepted by the user (2026-12-31); was: open (seen with a script in the browser; a known limit of the fix of BUG-130)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-130)
- **Test cases:** none yet

## What happens
It takes three rare conditions together: nothing fits into the phone's storage, the changes were made while Home Assistant couldn't be reached, and it is reachable again at the moment the page is left. All of the page's unsent changes then go out at the same time, so their order at the server varies.

| Made before leaving | Wrong at the end |
|---|---|
| Tick, „Erledigte entfernen“, „Rückgängig“ | the item is gone from the list (3 of 4 runs) |
| Tick, untick | the item is still ticked (2 of 4) |
| „Erledigte entfernen“, then tick another item | that item is gone (2 of 4) |
| Add, then tick the new item | the item is there but not ticked (4 of 4) |

Before BUG-130 all of these changes were lost.

Another order, from reading the code (found 2026-12-31 by the fixer of BUG-138): a tick made offline is stored; then the storage fills up and the same item is unticked, only in the page. On leaving, the untick goes out at once, and the stored older tick at the next opening, so the item is ticked again.

With a second tab open, „add, then tick the new item“ now ends the same way as with one tab: on the list, but not ticked (11 of 12 runs). The tick can reach the server before the added item; it changes nothing there, but its id counts as applied, so the repeat from the second tab, in the right order, is ignored (decision 0103). Before that decision the item ended ticked, but was there twice.

## Steps to reproduce
Fill `localStorage` until nothing fits, make the add-on unreachable, make the changes above, make it reachable and leave the page at once.

## Expected
The changes take effect in the order they were made.

## Cause
`sendLast()` in `meal_planner/app/static/js/shopping-store.js` starts one request with `keepalive` per change; a page that goes away can't wait for one answer before it sends the next.

## Fix idea
Send them as one request that the server applies in order (a list of changes), which would also suit the ids of [BUG-135](BUG-135-two-tabs-over-http-send-shopping-change-twice.md). For the stored older tick: when a tick that only the page has goes out on leaving, take the stored older ticks of the same item off the queue. Very rare, so parking it is reasonable. Release: Essensplaner patch.
