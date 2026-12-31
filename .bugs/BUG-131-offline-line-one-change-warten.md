# BUG-131 — The offline status line says „1 Änderung warten“

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the fixer of BUG-105)
- **Test cases:** none yet

## What happens
With exactly one waiting change the line on top says „Offline. … (1 Änderung warten)“.

## Steps to reproduce
Go offline and make one change.

## Expected
„(1 Änderung wartet)“.

## Cause
`statusLine()` in `shared/app/static/js/ui.js` always writes `warten`; the online text below it does tell one from several.

## Fix idea
`waiting === 1 ? 'wartet' : 'warten'`, in `shared/` and synced. Several UI tests of the Ernährungstagebuch expect the wrong text and need the new one. Release: patch of both.
