# BUG-071 — A quickly refused change in the Ernährungstagebuch is covered by a success toast

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-28, during `/bugfix` (the fixer of BUG-055, which fixed the same race in `saveMeasure()`)
- **Test cases:** none yet

## What happens
Many actions queue a change with `change()`, then `await render()`, then show a success toast („eingetragen“, „gelöscht“, „kopiert“, „Gespeichert“). If the server refuses the change (400/409) while the page is being drawn again, the refusal toast „Nicht gespeichert: …“ appears first and is then replaced by the success toast: the person sees success for a change that was dropped.

## Steps to reproduce
Route `PUT api/entries/*` to answer 400 and slow the `GET` requests of the redraw a little, then enter or delete an entry: the last toast says it worked.

## Expected
The refusal message stays.

## Cause
The success toast follows an awaited render without checking whether the change already answered `null` (refused). Places: `nutrition_tracker/app/static/js/views/report.js` `deleteMeasure` (~:235); `views/add.js:310`; `views/diary.js` ~:175 (move), :183, :211, :269; `views/entry-form.js:144`, :262, :297, :314. E.g. `entry-form.js:143-145`:
```js
closeDialog();
await render();
toast(`${ids.length === 1 ? '1 Zutat' : `${ids.length} Zutaten`} eingetragen…`, {
```
BUG-055's fix of `saveMeasure()` skips the success toast when the answer is already a refusal (`sent === null`).

## Fix idea
One rule for all: keep the promise `change()` returns and skip the success toast when it has resolved to `null` by then (as `saveMeasure` does), or have `toast()` not replace a refusal toast shown during the same action. UI tests for one entry action and one diary action with a routed 400 and a slowed redraw. Release: Ernährungstagebuch patch.
