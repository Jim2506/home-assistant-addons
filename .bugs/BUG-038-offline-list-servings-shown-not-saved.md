# BUG-038 — Offline, the servings stepper on the shopping list keeps showing a count that was not saved

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while reviewing the offline paths of the shopping list)
- **Test cases:** MP-SHOP-024 (in .tests/essensplaner/07-shopping-list.md), which accepts the stale number ("may already be incremented locally") and expects the status line to switch to „Offline …“; MP-SHOP-010 for the online stepper

## What happens
Offline, tapping **+** or **−** of a recipe's servings under „Für N Rezepte“ on the Einkaufsliste changes the number at once, then shows the toast „Dafür ist eine Verbindung zu Home Assistant nötig.“. The number stays changed although nothing was saved (and nothing is queued), so the list looks as if it was now planned for more or fewer servings while the quantities below are still the old ones. The status line also stays „online“ until something else redraws the page. Only the next render (another action, reconnect, reopening the tab) shows the saved value again.

## Steps to reproduce
1. Put a recipe with 4 servings on the Einkaufsliste and open the list.
2. Go offline (flight mode, or stop the add-on's network).
3. Tap the servings **+** of that recipe twice.

## Expected
After the toast, the stepper shows the saved count again (4), its buttons are enabled as before, and the status line shows the offline state (as after any other redraw).

## Cause
`meal_planner/app/static/js/views/shopping.js:279-289` updates the shown number before the request, so fast taps add up:
```js
const servings = Math.min(100, Math.max(1, +shown.textContent + +el.dataset.delta));
shown.textContent = servings;
...
servingsQueue = servingsQueue.catch(() => {}).then(() => needsServer(() => api('shopping/recipes/' + el.dataset.id, 'PUT', { servings })));
```
`needsServer` (`shopping.js:258-269`) re-renders only on success; the offline branch does not:
```js
} catch (e) {
  if (!e.offline) throw e;
  list.markOffline();
  toast('Dafür ist eine Verbindung zu Home Assistant nötig.');
}
```
`list.markOffline()` (`static/js/shopping-store.js:28`) only sets a flag. The other callers of `needsServer` don't change the screen beforehand, so only the stepper is left wrong (and the status line for all of them).

## Fix idea
- Call `await render()` in the offline branch of `needsServer` (after `markOffline()`), so the stepper falls back to the stored servings and the status line shows „Offline …“. Since queued taps each fail on their own, the last render wins and shows the stored value.
- Tests: `meal_planner/tests/test_ui.py`, with the list on the page, make `shopping/recipes/<id>` PUT fail as offline (route abort), tap **+**: the toast shows, the stepper shows the old count again and the status line the offline text. Update MP-SHOP-024 to expect the old count.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
