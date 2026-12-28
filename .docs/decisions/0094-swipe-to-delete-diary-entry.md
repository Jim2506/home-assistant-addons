# 0094: Swipe left on a diary entry to delete it

- **Status:** accepted
- **Date:** 2026-12-28
- **Feature folder:** [.features/0003-swipe-to-delete-entry](../../.features/0003-swipe-to-delete-entry/)

## Context

Deleting a wrong entry in the Tagebuch took three steps: tap the entry, wait for the sheet, tap „Löschen“. User feedback asked for a left swipe on the row, as known from mail and to-do apps. The only swipe in either app was the Essensplaner's Kochmodus step swipe (review UX-13). Removals in both apps undo instead of asking (0020, 0048), and every gesture needs a tap or keyboard equivalent (0058).

## Decision

- **A full left swipe on an entry row deletes it at once**, with „Eintrag gelöscht“ / „Rückgängig“ in the snackbar: the same delete and undo (bulk `restore`) as the sheet's „Löschen“, one function `deleteEntryWithUndo` in `entry-form.js`. Offline it goes through the queue as before (0041).
- **The rule:** one finger; the first 10 px decide the direction; mostly vertical or to the right lets go (the page scrolls; rows have `touch-action: pan-y`); to the left the row follows the finger over a layer in the error colour with the delete icon and „Löschen“. Released past 40 % of the row's width (at least 60 px) with `|dy| < |dx| / 2` it deletes; otherwise it slides back. The click a browser may send after a drag is dropped.
- **Where:** only the diary's entry rows. Not in „Auswählen“ mode (the selection bar deletes there; a swipe on a row of the page still loading is ignored too), not on the waiting offline-barcode rows (user decision), not while a sheet or question is open. Products, recipes, favourites and measurements get no swipe.
- **The gesture is a shortcut only:** tap, Enter/Space and the selection bar stay; screen readers see no change.
- **Code:** `nutrition_tracker/app/static/js/swipe.js`, tracker only, with no tracker imports: `install(run, under)` gets the function that runs an action by name (`core.js`'s `runAction`; `core.js`'s `on()` now also keeps the actions by name) and the constant markup of the layer. Rows declare `data-swipe="<action>"`. `app.js`'s background redraw waits while a finger is on a swipe row; a render that was already under way follows: the drag carries on with the same row of the new page (its action and `data-id`).
- **The Essensplaner gets no row swipe** (user decision): its rows don't map to "delete" (a shopping row ticks on tap), and one gesture meaning tick in one app and delete in the other would be worse than none. If it gets one later, `swipe.js` moves to `shared/` unchanged (0076, 0083).

## Consequences

- Ernährungstagebuch 0.16.0; the Essensplaner and the shared files are unchanged.
- Accidental deletes are possible; the direction lock, the threshold and undo cover them. Two quick deletes keep only the second's undo, as with the sheet.
- How the gesture feels next to the phone's own edge gestures (Android gesture navigation, iOS) is checked by hand: NT-DIA-027 in `.tests/ernaehrungstagebuch/03-diary.md`.
