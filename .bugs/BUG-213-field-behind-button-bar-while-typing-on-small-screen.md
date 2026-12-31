# BUG-213 — When the phone's keyboard opens, a single-line field can stay hidden behind the buttons while you type

- **Add-on:** both (shared)
- **Severity:** low
- **Status:** open (reproduced in Edge with a smaller window; on a real phone not checked)
- **Found:** 2026-12-31, during `/bugfix` (the verifier of BUG-166); older than that fix
- **Test cases:** none yet

## What happens
BUG-166 keeps a field above the button bar when it gets the focus, and „Zubereitung“ also while typing. If the visible area shrinks afterwards, as when the keyboard opens, a single-line field ends up behind the bar and stays there while you type.

| Field, page 390x400 | Position after typing | Bar starts at |
|---|---|---|
| „kcal“ | 368 to 413 px | 271 px |
| „Arbeitszeit“ | 369 to 413 px | 271 px |
| „Portionen“ | 239 to 283 px | 271 px |

## Steps to reproduce
1. Essensplaner at 390x820: edit a recipe and tap „kcal“.
2. Make the window 390x400 (on a phone: the keyboard opens).
3. Type.

Check on a real phone first: it may scroll the field into view itself when the keyboard opens.

## Expected
The field being typed in is visible above the bar.

## Cause
`shared/app/static/css/base.css`: while typing, the browser scrolls to the cursor and ignores `scroll-margin-bottom`. The `scroll-padding-bottom` that helps there is only set for `textarea:focus`.

## Fix idea
The padding for inputs too brought the field back, but at 1280x720 Tab then left the lower part of „Zubereitung“ behind the bar, so that alone isn't enough. Another way: when the size of the visible area changes (`visualViewport` `resize`), scroll the focused field to above the bar.
