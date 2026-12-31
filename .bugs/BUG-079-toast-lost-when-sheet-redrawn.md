# BUG-079 — A toast shown while a sheet is open is lost when the sheet is drawn again

- **Add-on:** both (shared)
- **Severity:** medium
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-28, while implementing feature 0006 at commit `ba85e6d` (Essensplaner 0.43.0, Ernährungstagebuch 0.16.0)
- **Test cases:** none yet

## What happens
In the Essensplaner, „Zeiten und Nährwerte ermitteln“ on a recipe fails, for example when Claude answers with an error. The recipe sheet is drawn again, but the error message never shows: the person sees the button back and doesn't learn why nothing happened. The same happens to any toast that a handler shows just before it opens or redraws the sheet (`#dlg`) with `openDialog()`.

## Steps to reproduce
1. Essensplaner, open a recipe and tap „Zeiten und Nährwerte ermitteln“.
2. Let `POST api/recipes/<id>/facts` answer 500 („Kaputt“) or 502.
3. No toast appears. In the UI test, `#toast` stays empty.

## Expected
The toast with the error stays visible for its usual time, as everywhere else (decision 0020: messages through `toast()`).

## Cause
- `toast()` moves `#toast` into the open dialog, so it shows above the modal (`shared/app/static/js/ui.js`, `toast`: `([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(t)`).
- `openDialog()` then replaces the dialog's whole contents (`d.innerHTML = String(markup)` in `openDialog`, `ui.js`), and the toast element goes with them.
- `fillFacts` calls `toast(e.message)` and right after it `showRecipe(…)`, which opens the sheet again (`meal_planner/app/static/js/views/recipe.js`, `on('fillFacts', …)`).

`toast()` keeps the removed element in `toastEl` and puts it back the next time, so only this one message is lost.

## Fix idea
- `openDialog()` keeps the toast: take `#toast` out before replacing the contents and put it back after. Or `toast()` places it outside the replaced contents.
- Tests: a UI test where „Zeiten und Nährwerte ermitteln“ fails and the toast shows the message; a JS test of `toast()` followed by `openDialog()`.
- Release: patch bump of both add-ons, CHANGELOG; `ui.js` edited in `shared/` and synced.
