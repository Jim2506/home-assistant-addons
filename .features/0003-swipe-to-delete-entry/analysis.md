# Analysis: Swipe left on a diary entry to delete it

## Need

A person who entered something wrong (wrong product, entered twice, a test entry) wants it gone with one gesture. Today it takes three steps: tap the entry (`openEntry`, `nutrition_tracker/app/static/js/views/diary.js:126`), wait for the sheet, tap „Löschen“ (`entry-form.js:280` quick entry, the same button in the amount form; handler `deleteEntry`, `entry-form.js:309-319`). Several entries at once already go through „Auswählen“ and the selection bar (`diary.js:36`, `selectBar` `diary.js:117-124`, `bulkDelete` `diary.js:207-213`). Both of these have undo.

It concerns each person's own diary (per HA user), several times a week at most: deleting is a correction, not the main flow. The gain is small but real, and swipe-to-delete is what people know from mail and to-do apps on their phone, so it reads as expected, not as something new to learn.

Nothing in `.docs/decisions/` or "Considered and dropped" in `.docs/backlog.md` rules out a row gesture. The only swipe in either app is the step swipe of the Essensplaner's Kochmodus (`meal_planner/app/static/js/views/cook.js:320-336`, review UX-13), which this follows in its rules (60 px, mostly horizontal).

The user wrote „auf Produkt“; in the Tagebuch a row shows a product's picture and name, so this is the diary entry (`.row.entry`, `diary.js:73-82`). Products themselves (Produkte page) are shared by all persons and deleting one asks first (0048: "Deleting recipes, collections and products keeps asking"), so a quick gesture there is wrong.

## Where it fits

Ernährungstagebuch only, Tagebuch tab, the entry rows of the three meal sections.

```
 Abend                              620 kcal · F 20 · KH 70 · E 30   +
 ┌────────────────────────────────────────────────────────────────┐
 │ [img] Haferflocken  Kölln          │▓▓▓▓▓▓▓▓▓▓▓▓▓ 🗑 Löschen │   <- row slides left with the finger,
 │       80 g · 19:30         300 kcal│▓▓▓▓▓▓▓▓▓▓▓▓▓            │      behind it the error colour with the
 └────────────────────────────────────────────────────────────────┘      delete icon and „Löschen“
  released past the threshold:  row gone, snackbar „Eintrag gelöscht   Rückgängig“
  released before it:           row slides back, nothing happens
```

- **Reuses:** `deleteEntryNow` (`entry-form.js:38`) and the undo of the sheet's „Löschen“ (`entry-form.js:309-319`): the same snackbar text „Eintrag gelöscht“ with „Rückgängig“ (0020, 0048). The two paths share one function so they cannot drift apart. `icon('delete')` (already used, `diary.js:103,122`), the error colour from the HA theme (`var(--error-color)`, 0019; `.btn.danger` uses it).
- **Which rows:** entries (`button.row.entry`) only. Not in „Auswählen“ mode (the rows are then checkbox labels, `diary.js:78-80`; the selection bar deletes there). Not the waiting rows of an offline barcode (`parkedRow`, `diary.js:85-89`): their tap leads to „Verwerfen“, they are rare and short-lived. Not products, recipes, favourites, measurements or other lists (see Options).
- **Equivalents (0058):** the gesture is a shortcut only. Tap and keyboard keep opening the entry sheet with „Löschen“, and the selection bar stays; nothing is reachable only by swiping. Screen readers see no change.
- **Essensplaner:** no change. Its rows don't map to "delete": a shopping row is a checkbox label whose tap ticks it, and derived items can only be ticked or taken off with their recipe (`meal_planner/app/static/js/views/shopping.js:57-65`); plan entries have their ⋮ menu with undo. A left swipe that ticks on one app and deletes on the other would be worse than none. If the Essensplaner gets a row swipe later, the helper moves to `shared/` then (0076/0083); see Options.
- **Docs:** `nutrition_tracker/DOCS.md:59` gets the gesture next to „Eintrag antippen“.

## Architecture

Frontend only. No route, service, schema, Claude call, link or sensor changes.

- **New `nutrition_tracker/app/static/js/swipe.js`** (tracker only, not shared): one delegated listener set on `document` (`touchstart`/`touchmove`/`touchend`/`touchcancel`, passive, as in `cook.js:324-336`) for elements with `data-swipe="<action>"`. It:
  - starts only for one finger on such an element, and not while a dialog is open (`#dlg[open]`, `#ask[open]`);
  - decides direction on the first ~10 px of movement: mostly vertical → it lets go for the whole touch (the page scrolls as before); mostly horizontal and to the left → the row follows the finger via `transform: translateX(...)` and a class that shows the delete layer;
  - on release: left movement ≥ the threshold (proposed: 40 % of the row's width, at least 60 px like `cook.js:322`) with `|dy| < |dx| / 2` → runs the registered action with the element (same contract as `on()` handlers in `ui.js:175`); else the row slides back;
  - swallows the `click` that a browser may send after a drag, so the entry sheet does not open behind the delete;
  - exposes `swiping()` (true during a drag) so a background redraw waits.
  Rows get `touch-action: pan-y` so the browser keeps vertical scrolling and hands horizontal moves to the page.
- **`nutrition_tracker/app/static/js/views/diary.js:81`**: the entry button gets `data-swipe="swipeDeleteEntry"`; a new handler `on('swipeDeleteEntry', …)` calls the shared delete-with-undo.
- **`nutrition_tracker/app/static/js/views/entry-form.js:309-319`**: the body of `deleteEntry` becomes an exported `deleteEntryWithUndo(id)` (delete, render, snackbar „Eintrag gelöscht“ / „Rückgängig“ with the bulk `restore`); the sheet's handler closes the dialog and calls it.
- **`nutrition_tracker/app/static/js/app.js:27-33`**: the background redraw (`typing()` guard, 0048) also waits while `swiping()`; otherwise a sync that lands mid-gesture replaces the row under the finger.
- **`nutrition_tracker/app/static/css/app.css`** (near `.row.entry`, line 18): the delete layer behind the row (`::before`/a wrapper with the icon and „Löschen“ on `var(--error-color)`), the slide-back transition, none under `prefers-reduced-motion` (as `base.css:53`).
- **Offline (0041):** unchanged path. `deleteEntryNow` goes through `change()` (`store.js:291`), which updates the phone's copy at once and queues `DELETE api/entries/{id}` with `base` (0045). An entry still waiting to be sent is deleted the same way as from the sheet today.
- **Privacy:** only the person's own rows are on the page; the server checks the person as today.
- **Shared files:** none changed. `ui.js` stays as it is.

### Data and upgrade

None. No table, column, migration, `REFERENCES` or backup change. Existing installs get the gesture with the update; the app's service-worker-free reload after updates (0058) picks up the new module.

## Options considered

1. **Full swipe deletes, with undo (chosen).** One gesture as asked; the snackbar's „Rückgängig“ is the safety net, which is how the app already treats removals (0020, 0048: undo over asking). Matches the user's "schnell".
2. **Swipe reveals a „Löschen“ button that is then tapped** (iOS mail style). Safer against accidental swipes, but two steps again, plus a "revealed" state to close on scroll or tap elsewhere. With undo in place the extra step buys little.
3. **A delete icon on every row.** Visible and accessible, but clutters 10–20 rows a day and sits next to the row's own tap target; accidental taps are more likely than accidental swipes.
4. **Generic helper in `shared/app/static/js/ui.js` now, used by both apps.** Follows 0076 literally but bumps both add-ons for an Essensplaner that has no row where "swipe = delete" fits (see Where it fits). The tracker-local `swipe.js` is written without tracker imports so it can move to `shared/` unchanged when a second user appears.

Left out on purpose: swipe right (e.g. "copy to today"), the parked offline-barcode rows, products/recipes/favourites/measurements, the Essensplaner, a haptic buzz (`navigator.vibrate` isn't available in the iOS app), mouse drag on desktop (desktop has tap and the selection bar).

## Acceptance criteria

- **AC-1** In the Tagebuch, a one-finger touch drag on an entry row from right to left by at least 40 % of the row's width (and at least 60 px), mostly horizontal (`|dy| < |dx| / 2`), removes that entry from the day: the row is gone, the slot and day totals drop by its kcal, and `DELETE api/entries/{id}` is sent (or queued when offline). No sheet opens and no question is asked.
- **AC-2** After a swipe delete the snackbar shows „Eintrag gelöscht“ with „Rückgängig“; tapping „Rückgängig“ brings the entry back with its values, slot and time (the same `entries/bulk` `restore` as the sheet's „Löschen“).
- **AC-3** A shorter left drag (below the threshold), a right drag, or a mostly vertical drag deletes nothing and opens nothing: the row ends in its place, the entry count and totals are unchanged, and a vertical drag scrolls the page as before.
- **AC-4** While the finger moves left past the direction decision, the row moves with it and a layer behind it shows the delete icon and „Löschen“ on the theme's error colour; released below the threshold, the row returns to its place.
- **AC-5** A plain tap on an entry row still opens the entry sheet (with „Löschen“), and Enter/Space on the focused row does the same; the selection bar's delete is unchanged. In „Auswählen“ mode, on a waiting offline-barcode row, and while a sheet or question is open, a swipe deletes nothing.
- **AC-6** Offline, a swipe delete takes the entry off the phone's copy at once and counts as one waiting change in the status line; once online it reaches the server, and „Rückgängig“ before or after that brings the entry back.
- **AC-7** A background redraw (sync, return to the app) during a swipe does not replace the row under the finger; it happens after the touch ends.

## Release

- Ernährungstagebuch: 0.15.8 → 0.16.0 (minor, new feature); shared files changed: no.
- Essensplaner: unchanged.
- Docs: decision record (new, e.g. "Swipe to delete a diary entry", linking `.features/0003-swipe-to-delete-entry/`), `architecture.md` yes (tracker frontend module list: `swipe.js`, diary rows), `DOCS.md` yes (`nutrition_tracker/DOCS.md:59`), `CHANGELOG.md` entry, no backlog item. Manual scenario in `.tests/ernaehrungstagebuch/03-diary.md` next to NT-DIA-008.

## Risks

- **Accidental deletes while scrolling.** A diagonal scroll could read as a swipe. Mitigated by the direction lock on the first movement, the 40 %/60 px threshold, `|dy| < |dx| / 2`, and undo for 5 s. Undo is the real net; the snackbar replaces an older one, so two quick deletes only keep the second's undo (the same as today's sheet).
- **System back gesture at the screen edges.** Android's gesture navigation and (if enabled) iOS's edge swipe take touches that start at the very edge before the page sees them; the rows start 16 px in (`.list { margin: 0 16px }`, `base.css:160`), so a swipe started on the row reaches the page. Not checked on a device yet: the manual scenario must cover the Companion app on Android with gesture navigation and on iOS.
- **Click after drag.** Some browsers send a `click` after a short drag; unsuppressed, the sheet would open on a deleted entry. Covered by AC-1 ("no sheet opens").
- **Performance.** One delegated passive listener set, `transform` only (no layout), no work for vertical scrolls after the first move. Negligible on a phone.
- **Security / cost / data:** no new endpoint, no Claude call, no data model change; the delete is the existing, person-checked one with 0045's `base` check.
- **Tests.** Browser tests must synthesize touch events (`TouchEvent` with `has_touch=True`, as `meal_planner/tests/test_ui.py:1598-1624` does for the Kochmodus); pointer events would not be needed.

## Open questions

Answered by the user on 2026-12-28: all three as proposed (see `request.md`).

1. Should a full swipe delete at once (with undo), or only reveal a „Löschen“ button to tap? Proposed default: delete at once with undo.
2. Should the waiting offline-barcode rows („Unbekanntes Produkt“) also be swipeable (to „Verwerfen“, with undo)? Proposed default: no, entries only.
3. Should the Essensplaner get a row swipe too (e.g. Einkaufsliste: swipe to tick or to remove a hand-added item)? Proposed default: no, not in this feature; a separate request if wanted.

## Recommendation

**go**: a small, frontend-only change to one add-on that reuses the existing delete, undo and offline queue unchanged, keeps tap, keyboard and the selection bar as equivalents (0058), and follows the app's "undo instead of asking" rule (0020/0048). The only real uncertainty is how the gesture feels next to the phone's own edge gestures in the Companion app, which the manual scenario has to check on a device.
