# BUG-150 — A value at exactly x,x5 changes by up to 1 kcal once it is sent

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (reproduced in a browser with quick entries; for products only the arithmetic)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-128)
- **Test cases:** none yet

## What happens
The phone and the server round an entry's values to tenths differently. Until the entry is sent, the app can show 1 kcal more than afterwards, even „1 kcal zu viel“ in red that then disappears. Of 10,000 values ending in 5 hundredths, 409 change the whole kcal; for product amounts in 5 g steps it is about 0.4 %.

## Steps to reproduce
1. Set the kcal goal to 370 and go offline.
2. Tagebuch → Schnelleintrag with 370,45 kcal: „371 kcal gegessen von 370 · 1 kcal zu viel“.
3. Go online and reload: „370 kcal … noch 0 kcal“; the database holds 370.4.

## Expected
The same number before and after sending.

## Cause
The phone rounds halves up (`Math.round(v * 10) / 10`, `r1` in `nutrition_tracker/app/static/js/store.js`, used in `entryOf`). The server uses Python's `round(v, 1)`, which rounds the exact binary value and takes exact halves to the even digit (`nutrition_tracker/app/diary.py`, `nutrition_tracker/app/products.py`).

## Fix idea
One helper on the server that rounds to tenths as the app does (`math.floor(v * 10 + 0.5) / 10`), used in those places and in `nutrition.totals()`; `whole()` in `ha_sensors.py` ([BUG-128](BUG-128-sensors-round-half-kcal-down.md)) can use it too. Values already stored stay. A table test that compares `entryOf` with the API's answer. Release: Ernährungstagebuch patch.
