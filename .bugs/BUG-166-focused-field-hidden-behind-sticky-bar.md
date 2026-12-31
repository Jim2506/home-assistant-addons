# BUG-166 — In a sheet with a sticky button bar, the focused field can lie hidden behind the bar

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** open (confirmed in code and measured in the browser; not tried on a phone)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-126)
- **Test cases:** none yet

## What happens
When the focus moves on, the browser scrolls the field only to the lower edge of the sheet, where the button bar covers it.

## Steps to reproduce
Ernährungstagebuch → Profil → „Produkte und Nährwerte“ → open a product → press Tab through the fields. Covered at 390x820: Kohlenhydrate, Fett, Zucker, gesättigte Fettsäuren; at 1280x720: kcal and Eiweiß; at 390x400 (as with the phone's keyboard open): 10 fields.

## Expected
The focused field is visible above the bar.

## Cause
`.actions.sticky` in `shared/app/static/css/base.css` lies over the end of the scrolling dialog, which has no `scroll-padding-bottom`.

## Fix idea
`scroll-padding-bottom` on the dialog, with the bar's height: it is 77 to 270 px high, so measured in `openDialog()` rather than fixed. UI test that tabs through the product form. Release: both, patch.
