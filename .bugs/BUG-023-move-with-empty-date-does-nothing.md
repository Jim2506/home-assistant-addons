# BUG-023 — „Verschieben“/„Kopieren“ with a cleared date silently does nothing

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-DIA-013 (in .tests/ernaehrungstagebuch/03-diary.md)

## What happens
In the Tagebuch's edit mode, „Verschieben“ (or „Kopieren“) of selected entries opens a dialog with „Tag“ and „Mahlzeit“. If the date is cleared, the button does nothing: no message, the dialog stays. Moving only to another meal on the same day requires the date to stay filled, which the user can't tell.

Related, same dialog family: in „Von einem anderen Tag kopieren“, clearing „Von“ also returns early (`loadSource`, `diary.js:231`), but leaves the previous day's choices and the enabled „Kopieren“ button, so „Kopieren“ copies the day that was shown before.

## Steps to reproduce
1. Tagebuch → select one entry → „Verschieben“.
2. Clear the „Tag“ field → **Verschieben**.

## Expected
A message in the dialog, e.g. „Bitte einen Tag wählen.“, as other forms do (`#mm`/`#fm` pattern); or the button disabled while the date is empty. In the copy dialog, a cleared „Von“ empties the choices and disables „Kopieren“.

## Cause
- `nutrition_tracker/app/static/js/views/diary.js:160-163`:
```js
on('bulkRun', async (el) => {
  const day = $('#bd').value;
  const slot = $('#bs').value || null;
  if (!day) return;
```
The dialog (`diary.js:148-157`, `targetFields` at `diary.js:141-146`) has no error element.
- `diary.js:229-231` — `loadSource` returns on an empty day without resetting `source`, `#cs` or `#cgo`.

## Fix idea
- Add `<p class="err" id="bm" role="status"></p>` to the bulk dialog and set „Bitte einen Tag wählen.“ when `!day` (the server's text for the bulk API, `diary.py:153`).
- In `loadSource`, on an empty day set `source = null`, clear `#cs` and disable `#cgo`.
- Tests: `nutrition_tracker/tests/test_ui.py` — empty date shows the message and sends nothing; cleared „Von“ disables „Kopieren“.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
