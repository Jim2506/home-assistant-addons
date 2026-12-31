# BUG-083 — „+“ on a recent item whose portion was deleted is refused and shows an entry with 0 kcal

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-066, seen in a browser; checked in the code by the session)
- **Test cases:** none yet

## What happens
„+“ (Noch einmal eintragen) enters the last amount again. If that amount was in a portion that has since been deleted from the product, the server refuses it with 400 „Für diese Einheit ist kein Gewicht bekannt.“ and the toast says „Nicht gespeichert: …“. The Tagebuch behind the still open dialog keeps showing „Brot, 2 × Scheibe (0 g), 0 kcal“ beside the real entry. Offline, the 0 kcal entry stays until the change is sent and refused.

## Steps to reproduce
1. Enter Brot (250 kcal, portion „Scheibe“ 40 g) as 2 Scheiben at Frühstück.
2. Produkte → Brot → delete the portion „Scheibe“, save.
3. Tagebuch → „+“ under Frühstück → „+“ on Brot.

## Expected
No refused request and no 0 kcal entry: the amount form opens with the default amount.

## Cause
- `nutrition_tracker/app/static/js/views/add.js:310-320` (`enterAgain`) sends `last_amount`, `last_unit` and `last_portion` without checking that the product still has that unit.
- `nutrition_tracker/app/static/js/store.js:284` (`entryOf`): `unitGrams()` gives null for the missing portion, so the grams are `amount * null = 0`.
- The stale row stays because `redrawSoon` in `app.js` doesn't redraw while `#dlg` is open; it only redraws once the dialog closes (read in the code, not tested).

## Fix idea
In `enterAgain`, when `unitGrams(basis, last_unit, last_portion)` is null, open `amountForm` with the product or recipe instead of saving. The same applies to a removed Stück or Packung weight (not tested). `amountForm` must not take the `last_*` of that item then: its `last` branch (`entry-form.js:155`) is never used today (see [BUG-066](BUG-066-remembered-portion-deleted-becomes-grams.md)), so remove it with this fix. A UI test with the steps above. Release: Ernährungstagebuch patch.
