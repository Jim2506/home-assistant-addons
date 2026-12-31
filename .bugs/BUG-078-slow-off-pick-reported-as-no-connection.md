# BUG-078 — A slow Open Food Facts pick or product save is reported as „Keine Verbindung zu Home Assistant“

- **Add-on:** both (Ernährungstagebuch; the Essensplaner when its products live in the tracker)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-28, by the analysis of feature 0006 at commit `f18aeff` (Essensplaner 0.43.0, Ernährungstagebuch 0.16.0)
- **Test cases:** none yet

## What happens
Picking an Open Food Facts result in „Eintragen“, or „Speichern“ of a product drafted from Open Food Facts, waits at most 20 s in the app. The server can take longer, because it first fetches the product and then downloads its picture. When the app stops waiting it shows „Keine Verbindung zu Home Assistant“, although Home Assistant is reachable, and the server goes on and saves the product. A second „Speichern“ after a scan then runs into the product that now exists.

## Steps to reproduce
1. Stub `products.lookup_off` to sleep 12 s and `product_data.off_image` to sleep 12 s.
2. In „Eintragen“, search a product and tap an Open Food Facts result.
3. After 20 s: „Keine Verbindung zu Home Assistant“; the product is in the list afterwards.

## Expected
Either the pick finishes, or a message names Open Food Facts as slow. The offline message is only for a missing connection to Home Assistant.

## Cause
- Client: `LOOKUP_MS = 20000` (`shared/app/static/js/product-form.js:12`) for `pickOff` (`nutrition_tracker/app/static/js/views/add.js:242`) and `saveProduct` (`product-form.js:356`). On a timeout `api()` throws its offline error.
- Server, one after the other:
  - `lookup_off` with a 15 s timeout (`shared/app/off.py:163`);
  - `off_image` with a 20 s `requests` timeout (`shared/app/product_data.py:104`), which limits each read, not the whole download.
- Essensplaner: `create_product` goes to the tracker with a 30 s timeout (`meal_planner/app/routes/products.py:102`).

## Decision by the user (2026-12-30)
Both: the server gives its whole Open Food Facts work (lookup and picture) an overall deadline and saves the product without a picture when the picture misses it, and the app's wait for these calls is longer than that deadline.

## Fix idea
- Give these calls a client timeout above the server's worst case (e.g. 45 s), and/or give the server's Open Food Facts work an overall deadline below the client timeout. A picture that misses the deadline is left off, as `off_image` already does when it fails.
- Tests: `test_api.py` (a pick whose lookup and picture together exceed the deadline still saves, without picture); a static check that the client timeout is above the server's worst case.
- Release: patch bump of both add-ons, CHANGELOG; the shared files are edited in `shared/` and synced.
