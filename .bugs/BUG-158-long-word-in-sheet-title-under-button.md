# BUG-158 — A long word in a sheet's title runs under the button beside it

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** open (seen in the Ernährungstagebuch at 320 px with a wide font; the header is shared)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-126)
- **Test cases:** none yet

## What happens
In the amount form at 320 px with a wide font, „Sonnenblumenkernen“ in the title runs under the heart button.

## Steps to reproduce
1. 320 px wide window with Verdana as the font; a product „Vollkornbrot mit Sonnenblumenkernen vom Bäcker“.
2. Tagebuch → „Frühstück eintragen“ → search for it and tap it.

## Expected
The word breaks, and the title stays beside the button.

## Cause
`.dlg-hd h3` in `shared/app/static/css/base.css` has `min-width: 0` but no `overflow-wrap`.

## Fix idea
`overflow-wrap: anywhere` there, perhaps with `hyphens: auto`. UI test that the title doesn't overflow. Release: both, patch.
