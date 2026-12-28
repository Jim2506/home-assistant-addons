# BUG-061 — A server error in a background refresh ends as an unhandled rejection and a stray toast

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.16.1 (/bugfix, 2026-12-28)
- **Found:** 2026-12-23, during `/bugfix` (the fixer of BUG-056)
- **Test cases:** none yet (closest: NT-OFF in .tests/ernaehrungstagebuch/09-offline.md)

## What happens
Two background refreshes in `store.js` pass their errors to `offline()`, which re-throws every error that is not "offline". A server error there (a 500, a 4xx) becomes an unhandled promise rejection. `ui.js` reports it through its `unhandledrejection` listener, so the raw message pops up as a toast although nothing the person did failed:

1. **`refetchFor()`**: after a queued change is refused, the days it touched are loaded again; a 500 on `GET api/entries` there ends unhandled.
2. **`cached()` with a copy on the phone**: the copy is shown, and the refresh behind it fails with a 500 (e.g. `api/products` while Produkte shows the copy); the error ends unhandled.

BUG-056 fixed the same pattern in `loadWeek()` and `prefetch()`.

## Steps to reproduce
1. Load the app once, so the products are on the phone.
2. Make `GET api/products` answer 500 (DevTools request blocking or a test route), open Produkte.
3. The copy shows, then a toast with the server's error text; the console has "Uncaught (in promise)".

(For `refetchFor`: have a queued change refused, e.g. 409 because it changed elsewhere, while `GET api/entries?from=…` answers 500.)

## Expected
The copy stays, the error is logged; no stray toast, no unhandled rejection.

## Cause
`nutrition_tracker/app/static/js/store.js`:
```js
const offline = (e) => {
  if (!e.offline) throw e;                    // :50
...
  fresh.catch(offline);                       // :142, cached(): the re-thrown error is never handled
...
  for (const d of days) fetchRange(d, d).then(...).catch(offline);   // :392, refetchFor()
```

## Fix idea
At both places: `.catch((e) => (e.offline ? offline(e) : console.warn(e)))`, as `prefetch()` does since BUG-056. UI tests with a routed 500 that check the page fixture sees no JavaScript errors.
