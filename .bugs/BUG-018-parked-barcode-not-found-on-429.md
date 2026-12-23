# BUG-018 — A barcode parked offline is marked „Nicht gefunden“ when Open Food Facts is rate-limited (429)

- **Add-on:** Ernährungstagebuch
- **Severity:** medium
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-OFF-013 (in .tests/ernaehrungstagebuch/09-offline.md)

## What happens
Barcodes scanned offline are parked and looked up when Home Assistant is reachable again. If the add-on answers 429 (its Open Food Facts limit of 15 product reads a minute, `PER_MINUTE["lookup"]`), the barcode is marked „Nicht gefunden: antippen zum Anlegen“ and is never tried again automatically, although Open Food Facts knows the product. With more than 15 parked barcodes this happens reliably in one sync, since `resolveParked` looks them up one after another. Since 0089 a 502/503/504 from the add-on (Open Food Facts unreachable) correctly keeps the barcode waiting; 429 is the remaining case. Any other unexpected error (e.g. 500) is also treated as "unknown".

## Steps to reproduce
1. Offline: scan 16+ different known barcodes (or one, after many Open Food Facts lookups within the minute) and park them with an amount.
2. Go online; let the sync run.

## Expected
On 429 (and on a server error) the barcode stays „Wird ergänzt, sobald Home Assistant erreichbar ist“ and is tried with the next sync; only a 404 „Produkt nicht gefunden“ marks it unknown.

## Cause
`nutrition_tracker/app/static/js/store.js:428-435`:
```js
} catch (e) {
  if (e.offline) return offline(e);
  if (e.unavailable) return; // Open Food Facts not reachable: the barcodes wait for the next sync
  put('parked', parked().map((p) => (p.id === x.id ? { ...p, unknown: true } : p)));
```
`unavailable` is set only for 502/503/504 (`shared/app/static/js/api.js:11,70`). The 429 comes from `nutrition_tracker/app/routes/products.py:78-81` (`except products.Busy … HTTPException(429, …)`), raised by `shared/app/off.py:58-61`.

## Fix idea
- In `resolveParked`, mark `unknown` only on `e.status === 404`; on 429 stop the loop and wait for the next sync (`return`), on other errors keep the barcode and count tries like the queue does (`RETRIES` in `api.js`).
- Tests: `nutrition_tracker/tests/test_ui.py` — a parked barcode with `POST api/products/off` routed to 429 stays waiting; with 404 it becomes „Nicht gefunden“.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry (`store.js` is tracker-only, not shared).
