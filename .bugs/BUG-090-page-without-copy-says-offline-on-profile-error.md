# BUG-090 — A page without a copy on the phone says „Keine Verbindung“ when the profile answers with a server error

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-067; not reproduced, checked in the code by the session)
- **Test cases:** none yet

## What happens
Before Home Assistant has named the person, `cached()` throws an offline error for every failed profile check. A page the phone has no copy of (Bericht, Produkte, Rezepte) then shows the offline notice, although Home Assistant answered with an error.

## Steps to reproduce
1. Load the app, then let `**/api/profile` answer 500 and reload.
2. Open the Bericht with a kind and period never opened before.

## Expected
The normal error page with the add-on's message, as BUG-067 does for the days.

## Cause
`nutrition_tracker/app/static/js/store.js`, `cached()`: `if (copy === undefined) throw offlineError();` whenever `personKnown()` is false.

## Fix idea
`throw (online && personError) || offlineError();`: `personError` exists since [BUG-067](BUG-067-server-error-read-as-offline-in-store.md). A UI test with the steps above. Release: Ernährungstagebuch patch.
