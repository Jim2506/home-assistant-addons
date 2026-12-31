# BUG-067 — A server error from the profile, or right after an offline spell, is still shown as "not on the phone"

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-28, during `/bugfix` (the verifier of BUG-062; checked in the code by the session)
- **Test cases:** none yet (closest: `test_a_day_that_fails_to_load_says_so_not_offline` and `test_a_week_that_fails_to_load_isnt_called_not_on_the_phone` in nutrition_tracker/tests/test_ui.py)

## What happens
BUG-056 and BUG-062 tell a server error apart from being offline when a week fails to load. Two paths in `store.js` still can't:

1. **The profile answers with a server error before the person is confirmed.** `checkPerson()` logs the error and returns false without touching `online`; `personKnown()` returns false, and `loadWeek()` returns `!!known()[day]`, i.e. `false`. The day notice then says „Dieser Tag ist nicht auf dem Handy gespeichert. … sobald Home Assistant erreichbar ist“ although Home Assistant answered, while the week strip on the same screen (online, since BUG-062) says „konnte nicht geladen werden“.
2. **After an offline spell, the first request answers with a server error.** `online` turns true again only through `reachable()`, i.e. after a request that succeeds. If Home Assistant is back but `GET api/entries` answers 500, `online` stays false until the next `sync()` (15 s tick or visibility change): the day notice names the error, but the week texts and the status line keep the offline wording.

## Steps to reproduce
1. Reload the page with `**/api/profile` answering 500, open Übersicht on a day older than the 14 days kept on the phone: the day notice speaks of the phone.
2. Go offline, then back online with `**/api/entries*` answering 500, pick an unloaded day: the week note and the strip labels say „nicht auf dem Handy gespeichert“.

## Expected
A load-error notice (as in BUG-056) whenever Home Assistant answered, and the week texts in the online wording.

## Cause
`nutrition_tracker/app/static/js/store.js`:
```js
function checkPerson() {                       // :71
  ...(e) => { if (e.offline) offline(e); else console.warn(e); return false; }
...
export async function loadWeek(day) {         // :207
  if (!(await personKnown())) return !!known()[day];   // a server error reads as "never loaded"
```
and `reachable()` (:56) is only called from successful answers, while any non-offline error answer (a 4xx/5xx from HA) also proves it is reachable.

## Fix idea
- Have `checkPerson()` keep the non-offline Error, and `loadWeek()` return it when the day isn't known (as it does for a failed fetch).
- Call `reachable()` for every answer that isn't an offline error (in `checkPerson()` and the fetch error branches of `loadWeek()` / `fetchRange()`), so `online` reflects that Home Assistant answered.
- UI tests with a routed 500 on `api/profile`, and on `api/entries` right after an offline spell.
- Release: Ernährungstagebuch patch.
