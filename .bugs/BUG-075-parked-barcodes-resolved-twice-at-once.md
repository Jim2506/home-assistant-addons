# BUG-075 — Two syncs at once look up the same parked barcode twice

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (partly fixed: the in-page guard came with BUG-057; a reliable test and the two-tab case remain)
- **Found:** 2026-12-28, during `/bugfix` (the verifier of BUG-057; first filed as BUG-069, renumbered because that number was taken the same evening; checked in the code by the session)
- **Test cases:** none yet (closest: NT-OFF parked barcodes in .tests/ernaehrungstagebuch/09-offline.md)

## What happens
`sync()` can run more than once at the same time: the `online` event, the 15 s tick and a visibility change each start one (`app.js:58-64`). Each calls `resolveParked()`, which has no guard of its own and awaits `POST api/products/off` (up to 20 s) per parked barcode. A second run during that wait goes through the same parked barcodes again: each is looked up twice at Open Food Facts (counting twice toward the add-on's per-minute limit, so a later barcode may meet a 429), and its entry is queued twice. `enterParked` sends `PUT entries/<id>` with the same id, so the diary ends with one entry, but the work and the limit are spent twice.

## Steps to reproduce
1. Offline, scan two or three barcodes not on the phone (they are parked).
2. Come back online while Open Food Facts answers slowly, and switch tabs (visibility change) within those seconds.
3. The server log shows each barcode looked up twice.

## Expected
Each parked barcode is looked up once per resolve, whatever starts it.

## Cause
`nutrition_tracker/app/static/js/store.js:454`:
```js
async function resolveParked() {
  if (!confirmed) return;
  for (const x of parked().filter((p) => !p.unknown && ownedHere(p))) {
    ...
      product = await api('products/off', 'POST', { ean: x.ean }, { timeout: 20000 });
```
No `resolving` promise like `flushing` for `flush()`; `sync()` (:486) calls it whenever `online`.

## Fix idea
Guard it like `flush()`: `resolving ||= (async () => { ... })().finally(() => { resolving = null; })`, and have `sync()` await that. A UI test: two syncs started back to back with a slow routed `products/off`, the route is called once per barcode. Release: Ernährungstagebuch patch.

## Progress (2026-12-28)
- Merged with BUG-057 (commit 4320c35): `resolveParked()` is guarded within one page (`resolving ||= lookUpParked().finally(...)`), and `sync()` awaits it. The BUG-057 test `test_after_an_offline_reload_the_queue_goes_out_at_once_and_a_parked_barcode_is_looked_up_once` catches the guard missing only 1 time in 3: a test that fails every time without the guard is still needed (route `products/off` slowly, dispatch `online` twice back to back, assert one call per barcode).
- **Two tabs** (found by the verifier of BUG-057): the guard is per page, the parked list is shared through localStorage, and `lookUpParked` is not inside the Web Locks `exclusive()` that `flush()` uses (`store.js` ~:340). Two tabs syncing at once each look up the barcodes, and the second save hits BUG-070. Fix: run `lookUpParked` inside `exclusive()` (own lock name, or the flush lock), and read `parked()` again before each lookup so a barcode another tab has entered is skipped.
