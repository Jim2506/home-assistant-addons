# BUG-046 — Offline, the week chart and week strip show days that aren't on the phone like days with 0 kcal

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed in Ernährungstagebuch 0.15.6 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, during `/bugfix` (noticed while checking the fix of BUG-019)
- **Test cases:** none yet (closest: NT-OVW-025 in .tests/ernaehrungstagebuch/07-overview.md; also NT-OVW-011, NT-OVW-016)

## What happens
Offline, for a week only partly on the phone (e.g. the week of the oldest prefetched day), the Übersicht since BUG-019 shows „–“ in the table for the days not on the phone and replaces the week sums with „Nicht alle Tage dieser Woche sind auf dem Handy gespeichert. …“. But:
- the bar chart of „Deine Woche“ draws those days as empty bars, exactly like a day where nothing was eaten;
- the week strip above (Übersicht and Tagebuch) shows an empty ring for them, and its label/tooltip says „…: nichts eingetragen“, which is not known.

Also, the BUG-019 UI test of the partial week checks the partial case only when the oldest loaded day is not a Monday: on one day of seven it asserts nothing about it.

## Steps to reproduce
1. Have entries every day for the last three weeks. Open the app online (the last 14 days are prefetched), then go offline.
2. Übersicht → go to the day 13 days ago (if that is not a Monday, its week starts with days not on the phone).
3. The table shows „–“ for the first days, the chart shows no bars for them, and the week strip shows empty rings with „nichts eingetragen“.

## Expected
Days not on the phone are marked the same way in all three places, e.g. a striped or dashed bar/ring and a label like „nicht auf dem Handy“ instead of „nichts eingetragen“.

## Cause
- `nutrition_tracker/app/static/js/views/overview.js:72-82` `weekChart()` draws every day from `d.kcal` (0 for a day not loaded) and doesn't look at `hasDay()`:
```js
<span class="bar ${goal && d.kcal > goal ? 'over' : ''}" style="height: ${((d.kcal / top) * 100).toFixed(1)}%"></span>
```
  while `weekTable()` does (`overview.js:94`: `if (!future && !hasDay(d.day)) return html\`<tr class="mut">…–…\``).
- `nutrition_tracker/app/static/js/week.js:39-50` `weekStrip()` (used by `views/overview.js:22` and `views/diary.js:40`):
```js
const label = `${longDate(d.day)}: ${d.count ? `${int(d.kcal)} kcal` : 'nichts eingetragen'}`;
```
- The test: `nutrition_tracker/tests/test_ui.py` `test_offline_overview_week_sums_only_when_the_whole_week_is_on_the_phone`, `if first.weekday():` around the partial-week checks; on the day the oldest prefetched day is a Monday the whole week is on the phone and that part is skipped.

## Fix idea
- `weekChart()` and `weekStrip()` take `hasDay(d.day)` into account for past days: a marked bar/ring (CSS class, e.g. `.missing`, theme colors only) and the label „nicht auf dem Handy gespeichert“. `weekData()` in `store.js` could add `known: hasDay(day)` to each day so both views don't call `hasDay` themselves.
- Tests: `nutrition_tracker/tests/test_ui.py`, offline, a week only partly on the phone marks those days in the chart and the strip (aria-label). Make the partial-week test independent of the weekday, e.g. pick a day whose week surely straddles the prefetch edge (`first + 1` when `first` is a Monday) or remove one loaded day from the copy.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry.
