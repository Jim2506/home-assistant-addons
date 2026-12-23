# BUG-054 — Text typed into „Artikel hinzufügen“ is lost when a server-only list action finishes

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (the verifier of BUG-038)
- **Test cases:** none yet (closest: MP-SHOP-024 in .tests/essensplaner/07-shopping-list.md)

## What happens
On the Einkaufsliste, the actions that need the server (servings **+**/**−** of a recipe, „Liste leeren“, removing a recipe, editing an item, „Zutaten auswählen“, the undo of a removal) redraw the whole page when their request ends, successfully or offline. The redraw replaces the „Artikel hinzufügen“ field `#n`, so what the user started typing there in the meantime is gone and the keyboard closes. With poor reception a request can take up to 8 s (the API timeout), long enough to start typing the next item.

The 5 s poll doesn't have this problem: it skips the redraw while `#n` has focus.

## Steps to reproduce
1. Einkaufsliste with a recipe on it, on a slow or dropping connection (DevTools: slow 3G, or offline after the tap).
2. Tap the recipe's servings **+**, then at once tap „Artikel hinzufügen“ and type „Milch“.
3. When the request ends (or fails with „Dafür ist eine Verbindung zu Home Assistant nötig.“), the field is empty and has lost focus.

## Expected
What was typed stays, with the focus (CLAUDE.md, frontend conventions: don't redraw an input the user is typing in).

## Cause
`meal_planner/app/static/js/views/shopping.js` `needsServer()` (around lines 258-270) calls `render()` on success and, since the fix of BUG-038, also offline, without the check the poll uses:
```js
const busy = () => state.tab !== 'shop' || document.hidden || $('#dlg').open || document.activeElement?.id === 'n' || checking.size > 0;
...
    await list.fetchList();
    await render();
...
    toast('Dafür ist eine Verbindung zu Home Assistant nötig.');
    await render(); // the status line says offline, the servings stepper shows the saved count again
```

## Fix idea
- Keep the value, the caret position and the focus of `#n` across the render and restore them afterwards (a small helper around `render()` in `needsServer`, or in the shopping view's render itself, so every redraw of the list keeps a field being typed in).
- Or, while `#n` has focus, redraw only the list part, not the add field.
- Tests: `meal_planner/tests/test_ui.py`, delay the servings request (route with a delay), type into `#n` meanwhile → after the answer the text is still there and `#n` has focus; the same with the request failing offline.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
