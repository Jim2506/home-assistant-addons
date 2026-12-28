# 0003: Swipe left on a diary entry to delete it

- **Status:** done
- **Kind:** feature
- **Requested:** 2026-12-28
- **Branch:** feature/0003-swipe-to-delete-entry
- **Base commit:** 09b06d5
- **QA commit:** 90fb965
- **Decision record:** [0094](../../.docs/decisions/0094-swipe-to-delete-diary-entry.md)

## Request

From user feedback on 2026-12-28 at commit `5d430ac` (Essensplaner 0.42.6, Ernährungstagebuch 0.15.7).

> Swipe-left gesture on a product to delete it quickly

German original: „geste nach links wischen auf Produkt um schnell zu löschen“

**What the app does today.** In the Tagebuch an entry (`.row.entry`, `nutrition_tracker/app/static/js/views/diary.js`) opens the entry form on a tap (`openEntry`, `diary.js:126`), which has „Löschen“ with undo (`deleteEntry`, `views/entry-form.js:309`). Several entries can be deleted through „Auswählen“ and the selection bar (`selectBar`, `diary.js:115`). Neither app has a swipe gesture on a row; the only swipe is the step swipe in the Essensplaner's Kochmodus (`meal_planner/app/static/js/views/cook.js:326`).

**Who gains:** anyone fixing a wrong entry: one gesture instead of open, „Löschen“.

**Related:** 0020 (undo via `toast(…, {action: 'Rückgängig'})` instead of asking), 0058 (back gesture and accessibility: the gesture needs a tap or keyboard equivalent), 0076/0083 (what both apps do should look and work the same: whether the Essensplaner's rows, e.g. the Einkaufsliste, should get the same gesture; a shared helper in `ui.js`), 0041 (offline: the delete goes through the queue as today). Open points for the analysis: which rows (entries only, also waiting „Gegessen?“ rows, products, favourites), what the row shows while swiping, the conflict with the page's vertical scroll and the browser's edge back gesture.

## Decisions by the user

2026-12-28, Gate A: approved with the analysis's 7 acceptance criteria, unchanged.

1. A full left swipe deletes at once, with „Rückgängig“ in the snackbar (no revealed „Löschen“ button).
2. Only diary entries are swipeable; the waiting offline-barcode rows („Unbekanntes Produkt“) are not.
3. The Essensplaner gets no row swipe in this feature; a separate request if wanted.

## Log

- 2026-12-28: proposed from user feedback.
- 2026-12-28: branch created from main at 09b06d5, analysis started.
- 2026-12-28: analysed (recommendation: go; Ernährungstagebuch only, 0.16.0); line references in the request corrected.
- 2026-12-28: approved by the user (defaults for all three open questions).
- 2026-12-28: tests written (10 failing: 9 browser, 1 static; manual NT-DIA-027).
- 2026-12-28: Gate B approved by the user; implemented (Ernährungstagebuch 0.16.0, decision 0094); two QA waits fixed for the CSP (see implementation.md).
- 2026-12-28: verified (all 7 criteria met; only BUG-055's known flaky test failed once, passed on rerun); done.
