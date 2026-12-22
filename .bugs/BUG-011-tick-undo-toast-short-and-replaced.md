# BUG-011 — The undo after ticking an item lasts 5 s and only the last tick can be undone

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** not a bug? (intended by decision 0067: "With fast check-offs each toast replaces the last, so only the last tick can be undone this way. The rest are under "Erledigt".")
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-SHOP-006 (in .tests/essensplaner/07-shopping-list.md)

## What happens
Ticking an item on the Einkaufsliste shows „„Milch“ abgehakt“ with **Rückgängig** for 5 seconds. Ticking a second item replaces the toast, so the first tick can no longer be undone from the toast; it has to be unticked under „Erledigt“.

## Steps to reproduce
1. Einkaufsliste with „Milch“ and „Brot“.
2. Tick „Milch“, then within 5 s tick „Brot“.
3. Look for a way to undo „Milch“ from the toast.

## Expected
As designed (decision 0067, lines 28-31): the toast belongs to the last tick; earlier ticks are undone under „Erledigt“. A product owner may still want a longer time or a combined „2 abgehakt · Rückgängig“.

## Cause
`meal_planner/app/static/js/views/shopping.js:163-166` (`checkNow`):
```js
if (checked) toast(`„${el.dataset.name}“ abgehakt`, { action: UNDO, run: () => change(...checkOps(el, false)) });
```
`toast()` (`meal_planner/app/static/js/ui.js:155-165`) has one element, default `ms = 5000`, and replaces any open toast. This matches `.docs/decisions/0067-*.md` ("Undo after a tick").

## Fix idea
None needed unless the decision is revisited. If it is: collect ticks made while the toast is open into one toast („2 Artikel abgehakt“) whose undo unticks all of them, and record that in a new decision superseding the 0067 line.
- Test (if changed): `meal_planner/tests/test_ui.py`, two quick ticks, one undo unticks both.
- Release (if changed): patch bump of the Essensplaner with a CHANGELOG entry.
