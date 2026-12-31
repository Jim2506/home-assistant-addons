# BUG-205 — Offline, choosing a period that isn't on the phone locks the whole Bericht

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code and reproduced)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-125); older than that fix
- **Test cases:** none yet

## What happens
The page is replaced by „… diese Seite ist nicht auf dem Handy gespeichert“, without the buttons for the kind and the period. Leaving the Bericht and coming back shows the same, so the period that is on the phone can't be reached and no weight can be entered there until the connection is back or the app is loaded anew. A server error does the same.

## Steps to reproduce
1. Open the Bericht with „1 Monat“.
2. Go offline.
3. Tap „1 Jahr“ (or „Hüfte“, if it was never opened).

## Expected
The buttons stay, and only the content below them shows the notice.

## Cause
`nutrition_tracker/app/static/js/views/report.js`: `reportKind` and `reportDays` set `view` before anything is loaded, and `registerView('report')` waits for `cached()`, which throws, before it draws the buttons.

## Fix idea
Catch the error in the view and draw the buttons with the notice in place of the cards; or go back to the previous choice with a toast. The first also covers opening the Bericht with a choice that was never loaded.
