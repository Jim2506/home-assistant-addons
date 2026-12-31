# BUG-138 — A tick made right before switching to another Home Assistant page is only sent at the next opening

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** open (reproduced in a browser against the app's own server; not tried behind Home Assistant's ingress proxy)
- **Found:** 2026-12-31, during `/bugfix` (the fixer and the verifier of BUG-130; the same before that fix)
- **Test cases:** none yet

## What happens
An item ticked less than 0.6 s before the page is replaced (another entry in the Home Assistant sidebar) mostly isn't sent then. It isn't lost: it goes out when the Essensplaner is next opened on that phone. Until then the other phones show the item as open. Closing the app or switching to another app sends it at once.

## Steps to reproduce
1. Open the Einkaufsliste in an iframe, as Home Assistant does.
2. Tick an item and remove the iframe within 0.6 s.
3. The server has the tick in 0 to 3 of 10 runs.

## Expected
The tick arrives at once.

## Cause
`flushChecks` runs on `pagehide` (`meal_planner/app/static/js/views/shopping.js`), but the browser breaks off the page's requests when it goes away, before the server has read them.

## Fix idea
`fetch` with `keepalive: true` arrived in 10 of 10 runs. But a tick sent ahead of the waiting queue does harm: a waiting „Erledigte entfernen“ then removes the item at the next opening. So send it only when nothing waits before it, and leave it in the queue (it is sent again at the next opening, so the server has to recognise it by its id, or it overwrites what another phone did since; [0103](../.docs/decisions/0103-shopping-changes-applied-once.md)). Release: Essensplaner patch.
