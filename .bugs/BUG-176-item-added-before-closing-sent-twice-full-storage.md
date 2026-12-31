# BUG-176 — With the phone's storage full, an item added right before the app is closed can be added twice

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-108)
- **Test cases:** none yet

## What happens
A change whose answer is still on its way is sent again when the page is closed. Ticks, clearings and undos can take that, an added item can't: it is on the server twice. The app shows both as one row, so it is hardly visible.

## Steps to reproduce
1. Fill the storage of the page (as the tests of BUG-130 do).
2. Add „Brot“ and close the app before the answer arrives.

The double sending was seen with an undo in the tests; for an added item it is read in the code.

It also happens without a full storage: the server saves the added item, the connection breaks off during the answer, and the next sync sends it again (reproduced in a browser).

## Expected
„Brot“ is on the server once.

## Cause
`sendLast()` in `meal_planner/app/static/js/shopping-store.js` skips only the changes in `last`, not the one `sendWaiting()` is sending at that moment. It can't know whether that request will still arrive, so skipping it could lose the item (BUG-130).

## Fix idea
Send the change's id along with an added item and let the server ignore a repeated one. This would also cover [BUG-135](BUG-135-two-tabs-over-http-send-shopping-change-twice.md). Release: Essensplaner patch.
