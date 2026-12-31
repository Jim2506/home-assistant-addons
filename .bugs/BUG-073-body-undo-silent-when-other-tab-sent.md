# BUG-073 — Rückgängig on a body value before the period does nothing when another tab sent the change

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-28, during `/bugfix` (the verifier of BUG-059; checked in the code by the session)
- **Test cases:** none yet

## What happens
With two tabs of the app open for the same person, a body value saved or moved onto a day before the Bericht's period in tab A may be sent by tab B. When the person then taps Rückgängig in tab A, no undo is queued and no message appears: the toast's action waits forever.

## Steps to reproduce
1. Two tabs, same person. In tab A, Bericht → save a value onto a day 60 days back while tab A can't send (e.g. its flush is waiting).
2. Let tab B send the queued change.
3. Tap Rückgängig in tab A: nothing happens.

## Expected
The undo happens, or a toast says it can't be undone here.

## Cause
`nutrition_tracker/app/static/js/views/report.js:167-170`:
```js
if (sent === undefined && undoWhenSent(queued.id, from?.value)) {
...
await answer; // sent, or by another tab (then this page never hears the answer)
```
`undoWhenSent` returns false when the change is no longer in the queue, and `answer` (store.js `answers`) only resolves for changes sent from this page.

## Decision by the user (2026-12-30)
Say that it can't be undone: a toast such as „Rückgängig ist hier nicht mehr möglich.“ when another tab sent the change. No storage shared between the tabs for this, no real undo.

## Fix idea
When `sent === undefined` and `undoWhenSent` returns false: load the day's value (or the change's answer) and undo from it, or show a toast such as „Rückgängig ist hier nicht mehr möglich.“ Never await forever. Release: Ernährungstagebuch patch.
