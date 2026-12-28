# 0097: Slow actions show that they are working

- **Status:** accepted
- **Date:** 2026-12-28
- **Feature folder:** [.features/0006-off-pick-loading-indicator](../../.features/0006-off-pick-loading-indicator/)

## Context

User feedback: after tapping an Open Food Facts result in „Eintragen“, the app seemed stuck for several seconds. The server was fetching the product and then its picture from Open Food Facts. Meanwhile `once()` (`ui.js`) only disabled the row, which `button:disabled` showed as pale. The same was true of recipe „Speichern“ (Claude sorts new ingredients, 0076), product „Speichern“ (picture download), „Importieren“ (photo upload) and the backup restore. The restore was not disabled at all, so it could be started twice. Pages already showed „Lädt …“ after 300 ms (0048). Some waiting texts, like „Suche bei Open Food Facts …“, used the clock icon, which also marks queued changes (0041).

## Decision

- **The busy state lives in the shared `once(el, fn, { busy })`.** If `fn` runs longer than `LOADING_MS` (300 ms, as 0048), `busy` (default `el`) gets:
  - `aria-busy="true"`;
  - a `.spinner.small` in place of its first icon, at the end of a `.row`, or in front of the text without an icon.

  One hidden `role="status"` region says „Lädt …“ while anything is busy. After `fn`, all of it goes, whether `fn` succeeded or failed. A quicker action shows nothing, so there is no flash.
- **The look:** `.spinner.small` is icon-sized and drawn in `currentColor`, with one transparent side, so it shows on a primary `.btn`, a tonal one, an `.icon-btn`, a chip and a row. A busy disabled button keeps opacity 1. With reduced motion it turns slowly, as `.spinner` does (0048).
- **The slow places run through `once()`:** recipe „Speichern“, product „Speichern“ (shared `product-form.js`), „Importieren“ and both restores. For a restore, the file input is disabled while its label shows the busy state (`{ busy: label }`).
- **One sign for "in progress"** (user decision): the waiting texts use `spinner()` from `ui.js` instead of the clock icon, or in front of a text that had no icon:
  - „Suche bei Open Food Facts …“, „… wird gesucht …“, „Strichcode wird gelesen …“, „Fotos werden gelesen …“;
  - „Werte werden geschätzt …“, „Wird ermittelt …“, „Claude räumt die Zutaten auf …“;
  - the import and bulk-run notices.

  The clock (`icon('pending')`) stays only for what is queued and not sent yet: the offline queue line and the pending marks in the diary, report and shopping list. `tests/test_frontend.py` counts the clocks that are left.
- Making the pick itself faster is a separate proposal (feature 0007).

## Consequences

- Essensplaner 0.43.2 and Ernährungstagebuch 0.18.1, patch releases (user decision). The shared files `ui.js`, `base.css` and `product-form.js` changed.
- Every present and future `once()` action gets the busy state without code of its own. Code that disables a button by hand for a request should use `once()` instead.
- The look on a real phone, with the HA themes, a screen reader and reduced motion, is checked by hand: X-UI-023 and NT-ADD-032 in `.tests/`.
