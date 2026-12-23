# BUG-037 — A parked barcode whose Open Food Facts data is unusable waits forever and blocks the ones after it

- **Add-on:** Ernährungstagebuch
- **Severity:** medium
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-018)
- **Test cases:** none yet (closest: NT-OFF-013 in .tests/ernaehrungstagebuch/09-offline.md, a 502 when Open Food Facts is down; NT-PROD-020 in .tests/ernaehrungstagebuch/05-products-and-bls.md, bad data from Open Food Facts)

## What happens
A barcode scanned offline is parked and looked up with `POST api/products/off` at every sync. When Open Food Facts knows the EAN but its data can't be stored as a product, the add-on answers 502 „Open Food Facts liefert für dieses Produkt unbrauchbare Daten.“ The app treats every 502 of the add-on as "a service behind it is down, try later" (BUG-018): the row keeps „Wird ergänzt, sobald Home Assistant erreichbar ist“, is never marked „Nicht gefunden: antippen zum Anlegen“, and no try is counted. The answer will be the same at every sync (the lookup is cached, and the data doesn't change), so it waits forever.

Worse, `resolveParked` stops at that barcode (`return`), so every parked barcode after it in the list is never looked up either. The user can only discard the row by hand.

A concrete case: a product that states only kJ, with an implausible `energy-kj_100g` between about 4185 and 5000. `off_draft` turns it into kcal = kJ / 4,184, i.e. 1001–1195 kcal, which passes the draft's own check (kJ ≤ 5000) but not `ProductIn` (`kcal ≤ 1000`).

## Steps to reproduce
1. Offline, scan (or type) an EAN whose Open Food Facts entry can't be stored (e.g. the kJ case above; in a test: stub `products.lookup_off` to return a draft with `kcal: 1100`). Merken. Then park a second, normal EAN.
2. Go online; let the sync run, and run it again.
3. Both rows keep „Wird ergänzt, sobald Home Assistant erreichbar ist“; the second barcode is never entered.

## Expected
Data that can't be stored is a final answer for this barcode: mark it „Nicht gefunden: antippen zum Anlegen“ (the user creates it by photos or by hand) and go on with the next parked barcode.

## Cause
`nutrition_tracker/app/routes/products.py:88-91` answers unusable data with the status of an outside service failure:
```python
try:
    product = ProductIn(**draft)
except ValidationError as e:
    raise HTTPException(502, "Open Food Facts liefert für dieses Produkt unbrauchbare Daten.") from e
```
`nutrition_tracker/app/static/js/api.js:11,70` sets `unavailable` for any 502 of the add-on, and `nutrition_tracker/app/static/js/store.js:453` in `resolveParked` stops without counting a try:
```js
if (e.unavailable || e.status === 429) return;
```
The other path (`refused(e) || tries >= RETRIES`, `store.js:456-458`) that marks it unknown is never reached. The kJ case: `shared/app/off.py:122-124` (`number(..., 5000)`, then `/ KJ_PER_KCAL`) against `shared/app/product_data.py:47` (`kcal: ... le=1000`).

## Fix idea
- Server: answer unusable data with a refusal, not a 502: e.g. 422 with the same text (it is final for this EAN). `refused()` then marks the parked barcode unknown and the loop goes on (`continue`). The add dialog's online pick shows the same German message either way.
- Optionally make the draft consistent with `ProductIn`: drop a kJ-derived kcal above 1000 (`number(kj / KJ_PER_KCAL, 1000)`), so such a product becomes a draft without kcal instead of unusable.
- Tests: `nutrition_tracker/tests/test_api.py` (or `test_products.py`), `POST api/products/off` with a stubbed unusable draft answers 422; `shared/tests/test_off.py`, kJ 4500 gives no kcal; `nutrition_tracker/tests/test_ui.py`, a parked barcode answered with unusable data is marked „Nicht gefunden“ and the next parked one is entered.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry (both add-ons if `shared/app/off.py` changes).
