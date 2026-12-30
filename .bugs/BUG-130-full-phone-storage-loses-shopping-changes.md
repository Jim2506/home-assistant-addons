# BUG-130 — With the phone's storage full, items added to the shopping list and ticks are lost

- **Add-on:** Essensplaner
- **Severity:** high (data loss, for ticks without any message; but rare)
- **Status:** open (confirmed in code and reproduced in a browser)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-105; checked in the code by the session)
- **Test cases:** none yet

## What happens
When `localStorage` is full, an item added to the Einkaufsliste isn't sent, even with a connection: the input is emptied and the toast shows the browser's English error. A tick stays on the screen but is never sent, and nothing is said. The browser gives about 5 MB per address, which the app shares with Home Assistant's own pages and the Ernährungstagebuch.

## Steps to reproduce
1. Open the Einkaufsliste with one item.
2. In the console: `Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }`.
3. Add „Brot“, then tick the first item. No request goes out for either.

## Expected
Both are sent, or the app says in German that they weren't saved.

## Cause
`meal_planner/app/static/js/shopping-store.js`: `store.set` writes unguarded, and `enqueue()` keeps a change only through it. `change()` in `views/shopping.js` calls it before drawing and sending; a tick runs in a timer, so its error reaches nobody.

From the code, not tried: in `flush()` the `store.set` that takes a sent change off the queue can throw as well, so the change would be sent again with the next flush, and `fetchList()` fails when it can't store the list.

## Fix idea
As in [BUG-105](BUG-105-full-phone-storage-loses-change.md): the cached list makes room for the queue; what still doesn't fit is kept in the page's memory and sent from there, with the same German note without a connection. UI tests with a `setItem` that throws, with and without a connection. Release: Essensplaner patch.
