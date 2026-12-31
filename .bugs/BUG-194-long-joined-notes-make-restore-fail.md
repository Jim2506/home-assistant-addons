# BUG-194 — A backup can't be restored and „Liste leeren“ can't be undone when an item's joined notes are longer than 200 characters

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** open (confirmed in code and reproduced through the API)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-171)
- **Test cases:** none yet

## What happens
Rare, but the app then refuses its own backup file. The shopping list joins the notes of all recipes that need an item, without a limit. Restoring accepts only 200 characters, and one such item gets the whole request refused.

## Steps to reproduce
1. Put two recipes with „Tomaten“ and different notes of about 125 characters each on the list.
2. Restore the file from `GET api/backup` with `POST api/backup`: 422 „Ungültige Eingabe: Einkaufsliste Artikel 1. Hinweis“.
3. Tap „Liste leeren“, then „Rückgängig“: „Ungültige Eingabe: Artikel 1. Hinweis“, and the list stays empty.

From the code, the undo of „Von der Liste nehmen“ too, if the item is ticked.

## Expected
What the app wrote or answered itself can be restored.

## Cause
`aggregate()` in `meal_planner/app/shopping.py` joins the notes without a limit, while `RestoreItemIn.note` in `meal_planner/app/models.py` allows 200 characters. The backup uses the same model.

## Fix idea
A much higher limit for `RestoreItemIn.note`, so backup files that already exist can be restored too. API tests for the backup and the undo. Release: Essensplaner patch.
