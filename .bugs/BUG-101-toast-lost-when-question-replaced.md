# BUG-101 — A question that replaces an open question drops the toast in it

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** fixed in both Essensplaner 0.44.0 / Ernährungstagebuch 0.19.0
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-079, reproduced by calling the functions of ui.js; checked in the code by the session)
- **Test cases:** none yet

## What happens
The same as [BUG-079](BUG-079-toast-lost-when-sheet-redrawn.md), but in `ask()`: a toast shown while a question is open disappears when a second question replaces the first. Rare.

## Steps to reproduce
With a question open, let a toast appear (e.g. „Das Add-on wurde aktualisiert.“), then call `ask()` again.

## Expected
The toast stays for its time.

## Cause
`shared/app/static/js/ui.js`, `ask()`: `d.innerHTML = …` replaces the dialog's contents and the toast element with them.

## Fix idea
Put the lines that keep the toast in `openDialog()` into a small helper and use it in both. A JS test like the one of BUG-079. Release: patch of both add-ons.
