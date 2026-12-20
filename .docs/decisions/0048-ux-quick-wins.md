# 0048: UX quick wins: undo instead of asking, loading and error states, 44 px targets

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0010](0010-offline-shopping-list.md) (the shopping list's offline queue), [0019](0019-visual-system.md) (look), [0020](0020-screen-redesign.md) (undo over asking), [0041](0041-tracker-offline.md) (the tracker's store), the review of 2026-12-20 (UX-1, UX-2, UX-3, UX-6, UX-8, UX-9, UX-10, FE-1, FE-8)

## Context

The review of 2026-12-20 found small things that make both apps clumsier than needed:

- **Shopping input:** adding an item redrew the list and closed the keyboard, so each item took another tap into the field.
- **Page changes:** a new tab kept the old scroll position, and the old content stayed until the new one had loaded (up to 8 s).
- **Errors:** a view that failed left the page empty or stale, with only a toast.
- **Removals without undo:**
  - "Liste leeren" asked first, against 0020;
  - "Erledigte entfernen" and taking a recipe off the list could not be undone;
  - a new tracker entry from the amount form had no "Rückgängig", unlike one entered again with "+".
- **"Woche auf die Einkaufsliste"** jumped to the list without saying what it did.
- **Touch targets:** chips, steppers and small icon buttons were 32–40 px, below the usual 44 px.
- **The tracker's filters:** fresh data in the background redrew the page and took the text field (and the keyboard) away while someone typed.
- **Fields:**
  - "2 Scheibe" instead of a plural;
  - number fields that change on a scroll wheel and take no decimal comma;
  - fields with a placeholder but no label.

## Decision

- **Shopping input:** after an item is added from the field, the new field gets the focus again. While it has the focus, background syncs don't redraw the list (as before for typing).
- **`render()` in both `core.js`:**
  - **Scrolling:** a new page (the tab, plus the collection in the Essensplaner) starts at the top. Redraws of the same page keep the position.
  - **Loading:** a new page that takes longer than 300 ms shows "Lädt …" with a spinner.
  - **Errors:** a view that fails shows its error message with "Neu laden" (the `reload` action renders again) instead of rethrowing. Offline stays the offline notice.
- **Undo of removals from the shopping list, on the server:**
  - `DELETE api/shopping` and `DELETE api/shopping/recipes/{id}` answer what they removed: the list recipes (plan entry, recipe, servings, left-off ingredients) and the items with their checked and cleared state.
  - `POST api/shopping/restore` takes that back in one transaction:
    - recipes whose plan entry or recipe is gone, or that are on the list again, are skipped;
    - the list is rebuilt;
    - manual items come back unless one with the same name and unit is there;
    - derived items get their checked and cleared state back.

    Sending it twice changes nothing.
  - `range` answers the ids it added, so "Woche auf die Einkaufsliste" can take them off again.
- **Undo of "Erledigte entfernen", offline too:**
  - the app keeps the checked items it shows and queues `{k: 'restore', items}` after the `clear` op;
  - the queue shows them again at once and sends them to `restore` when there is a connection.
- **"Liste leeren"** no longer asks; it shows "Einkaufsliste geleert · Rückgängig". Deleting recipes, collections and products keeps asking: they take more with them than a list.
- **The tracker's new entries:** saving a new entry from the amount form shows "… eingetragen · Rückgängig", which deletes it like the undo of "+".
- **Touch targets:**
  - `.btn` is at least 44 px high;
  - button and checkbox chips, stepper buttons, the icon buttons in headings and timer rows, and the suggestion buttons get an invisible `::after` of at least 44 × 44 px, so they keep their look;
  - chips that hold buttons of their own, and the `<select>` chip, are left out, because the overlay would cover their controls.
- **The tracker's redraws:** `app.js` doesn't redraw while the focus is in an input or textarea of the page. It tries again a second later. The redraw after returning to the app goes the same way.
- **Fields:**
  - portions read "2 × Scheibe (80 g)" (a portion's name has no plural), packages "1 Packung" / "2 Packungen";
  - the Essensplaner's servings and nutrition fields use `inputmode` instead of `type="number"`;
  - the import link is `type="url"`;
  - search fields, the import fields and the shopping input have an `aria-label`;
  - the shopping input has `autocapitalize="sentences"` and `enterkeyhint="done"`.
- **Not done:**
  - the back gesture closing sheets (UX-4): it touches HA's own navigation in the ingress iframe and needs testing on a device;
  - timers that ring with the app closed (UX-5);
  - the remaining polish of the review.

  They are in the backlog. FE-2 (the parent tab marked on subpages) was already done.

## Consequences

- Responses of `DELETE api/shopping` and `DELETE api/shopping/recipes/{id}` grew. Old clients ignore the extra fields. `range` answers `{added, ids}`.
- An undo of "Liste leeren" brings back the list as it was, including what had been checked or cleared. Recipes deleted in the meantime stay off.
- The shopping list doesn't redraw while the field has the focus. Changes from other phones appear when the field loses it, as they did while typing.
- A view error is no longer a toast: tests that expect one look for `.error-state`.
