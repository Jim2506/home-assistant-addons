# BUG-019 — Übersicht shows 0 kcal for a day that isn't on the phone, without a notice

- **Add-on:** Ernährungstagebuch
- **Severity:** medium
- **Status:** fixed in Ernährungstagebuch 0.15.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-OVW-025 (in .tests/ernaehrungstagebuch/07-overview.md)

## What happens
Offline, opening the Übersicht for a day the phone never loaded (e.g. older than the prefetched two weeks) shows 0 kcal eaten, empty macro bars and a week chart with zeros, as if nothing had been eaten. The Tagebuch shows „Dieser Tag ist nicht auf dem Handy gespeichert. …“ for the same day; the Übersicht says nothing.

## Steps to reproduce
1. Have entries 30 days ago. Open the app online (only the last 14 days are prefetched), then go offline.
2. Übersicht → go back to that day with the day navigation.

## Expected
The same offline notice as in the Tagebuch (and no "0 kcal" gauge for an unknown day).

## Cause
`nutrition_tracker/app/static/js/views/overview.js:14` ignores the result:
```js
await loadWeek(state.day);
const day = dayData(state.day);
```
`loadWeek` returns whether the day is on the phone (`static/js/store.js:203-213`). The Tagebuch uses it: `static/js/views/diary.js:27` `const have = await loadWeek(state.day);` and `diary.js:41` shows the notice.

## Fix idea
- `const have = await loadWeek(state.day);` in `overview.js`, and render the same `<p class="off">${icon('offline')}…</p>` notice as `diary.js:41` (ideally one shared helper in `week.js`), hiding the gauge/split for the unknown day. Days of the week strip not on the phone could be marked too (`hasDay`).
- Tests: `nutrition_tracker/tests/test_ui.py` — offline, Übersicht of a day not loaded shows the notice.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
