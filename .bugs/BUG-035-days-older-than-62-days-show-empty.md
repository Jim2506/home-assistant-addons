# BUG-035 — Days older than 62 days show empty in the Tagebuch and the Übersicht, even online

- **Add-on:** Ernährungstagebuch
- **Severity:** medium
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-019)
- **Test cases:** none yet (closest: NT-OVW-025 in .tests/ernaehrungstagebuch/07-overview.md, which covers the offline case)

## What happens
Online, going back more than 62 days in the Tagebuch or the Übersicht shows no entries for that day, although the server has them. Since the fix of BUG-019 (0.15.5) both views also show „Dieser Tag ist nicht auf dem Handy gespeichert. Was schon eingetragen ist, erscheint, sobald Home Assistant erreichbar ist.“, which is wrong while Home Assistant is reachable. The week strip and „Deine Woche“ of such a week show zeros. „Von einem anderen Tag kopieren“ with a source day that old says „Dieser Tag ist nicht auf dem Handy gespeichert.“ and can't copy.

The data is not lost: the server keeps every entry, and the Bericht (`GET api/report`) is not affected.

## Steps to reproduce
1. Have entries on a day more than 62 days ago (e.g. restore a backup, or enter one via `POST api/entries` with an old `day`).
2. Online, open Tagebuch and go back to that day with the day navigation (or the date picker).
3. Do the same in the Übersicht.

## Expected
Online, any day shows its entries from the server. Only offline may a day that isn't on the phone show the notice.

## Cause
`nutrition_tracker/app/static/js/store.js:172-193` `fetchRange()` stores the loaded range and then, in the same call, removes every day older than `KEEP_DAYS` (62, `store.js:19`) from the phone's copy, including the days it has just loaded:
```js
const oldest = iso(addDays(new Date(today() + 'T12:00'), -KEEP_DAYS));
for (const d of Object.keys(entries)) {
  if (d < oldest) {
    delete entries[d];
    delete fetched[d];
  }
}
```
`loadWeek()` (`store.js:204-213`) then returns `!!known()[day]`, which is `false` for such a day, and `dayData()`/`weekData()` read the (now empty) copy. The views treat `false` as "not on the phone": `views/diary.js:27,41`, `views/overview.js:14,30`, the copy dialog in `views/diary.js:244-248`.

`KEEP_DAYS` is meant to keep the offline copy small, not to hide older days online.

## Fix idea
- Keep the pruning, but don't let it remove what was just asked for: prune only days outside both the 62-day window and the range just fetched (or prune on start/sync only, not in `fetchRange`). An old week then stays on the phone until the next prune, which is harmless; alternatively keep old weeks in memory only, outside the stored copy.
- Make sure the notice „nicht auf dem Handy gespeichert“ only shows when the day really couldn't be loaded (offline), not when it was loaded and dropped.
- Tests: `nutrition_tracker/tests/test_ui.py`, online, an entry 70 days ago shows in the Tagebuch and the Übersicht without the notice; offline, the notice still shows for a day not loaded. A table test for the pruning rule if it becomes a pure function.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
