# BUG-002 — Editing the quantity of a waiting hand-added item stops it from being sorted in

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-SHOP-016 (in .tests/essensplaner/07-shopping-list.md)

## What happens
An item added by hand with an unknown name waits under „Noch nicht einsortiert“ (category „Sonstiges“, `category_pending` set) until the model sorts it in. If the user changes its quantity before that, the item is re-created without the waiting mark and stays in „Sonstiges“ for good.

## Steps to reproduce
1. API key set. On the Einkaufsliste add „Grillanzünder“ (a name the app doesn't know).
2. Before it is sorted in (within ~30 s), tap its pencil, enter „1“ „Packung“, leave the category as shown → **Speichern**.
3. Wait 3 minutes.

## Expected
„Grillanzünder“ is sorted into its category like any other waiting item, with the new quantity.

Actual: it stays in „Sonstiges“ and is never sorted in.

## Cause
`meal_planner/app/shopping.py:285-286` (`edit_item`) deletes the manual row and inserts a new one without `category_pending`:
```python
run(c, "INSERT INTO shopping(name,amount,unit,category,note,checked,manual) VALUES(?,?,?,?,?,?,1)",
    lead["name"], *quantity, category or lead["category"], notes, int(all(r["checked"] for r in rows)))
```
`lead["category"]` is the placeholder „Sonstiges“ written by `add_manual` (`shopping.py:149-151`). `categories.sort_in_list` (`meal_planner/app/categories.py:130`) only picks rows `WHERE category_pending IS NOT NULL`, so the new row is never looked at. The UI sends no category when it was left unchanged (`static/js/views/shopping.js:241-242`), so `category` is `None` here. The row select at `shopping.py:270` does not even read `category_pending`.

## Fix idea
In `edit_item`, read `category_pending` with the rows and carry it over when no category was chosen: insert `category_pending = None if category else min(pending of the rows)` (the earliest time keeps the wait short). A chosen category keeps clearing it, as `set_category` does.
- Test in `meal_planner/tests/test_api.py`: add an unknown item (key set, `categories.categorize` stubbed), `PUT api/shopping/item` with `amount`/`unit` only, run `categories.sort_in_list(now=…)` past `QUIET_S` → the item has the stubbed category; with a category in the PUT it is not sorted again.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
