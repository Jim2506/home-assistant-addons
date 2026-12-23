# BUG-056 — A server error while loading a week shows the offline notice „nicht auf dem Handy gespeichert“

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (the verifier of BUG-035)
- **Test cases:** none yet (closest: NT-OFF in .tests/ernaehrungstagebuch/09-offline.md)

## What happens
When `GET api/entries` fails with an error that is not "offline" (e.g. a 500, or a 4xx), the Tagebuch, the Übersicht and the copy dialog show „Dieser Tag ist nicht auf dem Handy gespeichert. Was schon eingetragen ist, erscheint, sobald Home Assistant erreichbar ist.“ for a week that was never loaded, although Home Assistant is reachable. The real error isn't shown anywhere, and the browser logs an unhandled promise rejection. At start, such an error in the prefetch also skips the `sync()` that ends `prefetch()`.

## Steps to reproduce
1. In a test (or with DevTools request blocking returning 500), make `GET api/entries?from=…` answer 500.
2. Open the Tagebuch and go to a week that is not on the phone.
3. The offline notice shows; the console has "Uncaught (in promise)".

## Expected
A short German note that the day could not be loaded (or the add-on's error text as a toast), not the offline notice; no unhandled rejection; the prefetch's `sync()` still runs.

## Cause
`nutrition_tracker/app/static/js/store.js`:
```js
const offline = (e) => {
  if (!e.offline) throw e;        // re-throws any other error
...
export async function loadWeek(day) {
  ...
  fresh.catch(offline);           // :211, the re-thrown error is never handled
  ...
  await (have ? Promise.race([fresh.catch(() => {}), ...]) : fresh.catch(() => {}));
  return !!known()[day];          // :214, "not loaded" becomes "not on the phone"
}
...
export async function prefetch() {
  ...
  await Promise.all([
    fetchRange(start, end).catch(offline),   // :497, a non-offline error rejects the whole Promise.all
```

## Fix idea
- In `loadWeek`, handle non-offline errors separately: log them (or `toast(claude.error_text`-style short German text via the existing error path) and return a distinct state (e.g. `'error'`), so the views can show „Der Tag konnte nicht geladen werden.“ instead of the offline notice; no unhandled rejection.
- In `prefetch`, catch the non-offline error so the rest (and `sync()`) still runs, e.g. `.catch((e) => { try { offline(e); } catch (err) { console.warn(err); } })`.
- Tests: `nutrition_tracker/tests/test_ui.py`, route `api/entries` to answer 500, open an unloaded week → no offline notice, the load-error note shows, no page error (`page.on('pageerror')`); offline still shows the offline notice.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
