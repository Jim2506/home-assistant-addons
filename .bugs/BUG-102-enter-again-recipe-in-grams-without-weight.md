# BUG-102 — „+“ on an own recipe last entered in grams is refused once the recipe has no weight any more

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-083, reproduced in a browser; checked in the code by the session)
- **Test cases:** none yet

## What happens
„+“ (Noch einmal eintragen) says „Kakao eingetragen“, but the server refuses the entry with 400 „Ein Rezept aus dem Essensplaner wird in Portionen eingetragen.“ and nothing is saved. The message is also wrong: it is an own recipe. Rare.

## Steps to reproduce
1. Create an own recipe „Kakao“ with 500 ml Milch and enter 200 g of it at Frühstück.
2. Change the recipe to a single ingredient without a product (e.g. „Kakao fertig“, 300 kcal) and no total weight.
3. Tagebuch → „+“ under Frühstück → „+“ on Kakao.

## Expected
The amount form opens with 1 Portion, as after a tap on the recipe. Nothing is refused.

## Cause
- A recipe without any weight gets a `per_portion` basis (`nutrition_tracker/app/nutrition.py`).
- `unitGrams()` (`app/static/js/store.js`) returns 1 for g and ml without looking at `per_portion`, so the check of [BUG-083](BUG-083-enter-again-deleted-portion-refused.md) in `enterAgain` lets it through.
- `app/diary.py` refuses every unit but the portion for such a basis, with a message that only names the Essensplaner's recipes.

## Fix idea
In `enterAgain`, check the unit against `unitOptions(basis, isRecipe)`, which offers only the portion for `per_portion`; or let `unitGrams` give null for other units there (then check its other callers). Reword the server's message so it fits own recipes too. A UI test with the steps above. Could go with [BUG-096](BUG-096-enter-again-without-kcal-lost.md), the same function. Release: Ernährungstagebuch patch.
