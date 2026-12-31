# BUG-100 — A toast on the page is covered and can't be tapped once a sheet opens

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-079, reproduced by calling the functions of ui.js; checked in the code by the session)
- **Test cases:** none yet

## What happens
A toast shown while no sheet is open sits on the page. When a sheet opens, the toast is behind it and can't be tapped, while its time runs out: „Rückgängig“ is lost.

## Steps to reproduce
Ernährungstagebuch: delete an entry („Eintrag gelöscht · Rückgängig“), then open any sheet within 5 s.

## Expected
The toast stays visible and usable above the sheet for its time.

## Cause
`shared/app/static/js/ui.js`, `openDialog()`: `d.showModal()` makes everything outside the dialog inert. Only `toast()` itself chooses where the toast sits, when it is shown. [BUG-079](BUG-079-toast-lost-when-sheet-redrawn.md) covers only a toast inside a sheet that is already open.

## Decision by the user (2026-12-31)
The toast moves along both ways: into the sheet when one opens, and back to the page when the sheet closes, for the rest of its time. „Rückgängig“ stays usable throughout; that it can briefly cover the sheet's buttons is accepted.

## Fix idea
After `d.showModal()`, move a toast that is showing on the page into the dialog and call `showPopover()` again. Two things to decide: it must not cover the sheet's buttons for long, and whether it goes back to the page when the sheet closes (else the undo is lost then). `ask()` opens its dialog the same way. A JS test like the one of BUG-079. Release: patch of both add-ons.
