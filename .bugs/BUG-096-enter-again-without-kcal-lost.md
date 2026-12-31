# BUG-096 — „+“ on a recent product that no longer has kcal says „eingetragen“, but nothing is saved

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-083, seen in a browser; checked in the code by the session)
- **Test cases:** none yet

## What happens
„+“ (Noch einmal eintragen) sends the entry without checking the product's kcal. The server refuses it, and the toast „Brot eingetragen“ is what the person sees.

## Steps to reproduce
1. Enter Brot (250 kcal) as 50 g at Frühstück.
2. Remove the product's kcal (allowed while no recipe uses it).
3. Tagebuch → „+“ under Frühstück → „+“ on Brot.

## Expected
Nothing is sent. The amount form opens with „Für „Brot“ sind keine kcal bekannt. Bitte im Produkt ergänzen.“, as after a tap on the item ([BUG-020](BUG-020-entry-of-product-without-kcal-vanishes.md)).

## Cause
`enterAgain` in `nutrition_tracker/app/static/js/views/add.js` doesn't check `basis.kcal`; the server refuses such an entry in `nutrition_tracker/app/diary.py`.

## Fix idea
In `enterAgain`, open the amount form when `basis.kcal == null`, too, as [BUG-083](BUG-083-enter-again-deleted-portion-refused.md) does for a missing unit. A UI test next to that one. Release: Ernährungstagebuch patch.
