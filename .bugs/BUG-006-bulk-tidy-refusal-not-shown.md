# BUG-006 — Starting the bulk tidy shows nothing when it is refused (daily limit)

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-ING-022 (in .tests/essensplaner/05-ingredients-and-cleanup.md)

## What happens
On the Zutaten page, „Ältere Rezepte aufräumen“ → **Aufräumen** → „Jetzt“ (or the batch choice) closes the dialog. If the server refuses the start, e.g. 429 because the person's `claude_daily_limit` is used up, nothing is shown: no toast, no running banner. The user doesn't know why nothing happens. The same refusal for „Zeiten und Nährwerte ermitteln“ shows the message as a toast.

## Steps to reproduce
1. Set `claude_daily_limit: 1`; use the one action (e.g. import a recipe).
2. Zutaten → „Ältere Rezepte aufräumen“ → **Aufräumen** → **Jetzt**.

## Expected
A toast „Für heute sind die 1 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“, as for the facts run.

Actual: the dialog closes and the section stays as it was.

## Cause
`meal_planner/app/static/js/views/ingredients.js:73-81` (`refreshTidy`) is used both for polling and for starting the run, and treats every error as "offline":
```js
try {
  tidying = await api('tidy', start ? 'POST' : 'GET', start || undefined);
} catch {
  return; // offline: the section stays as it was
}
```
`startTidy` (`ingredients.js:95-98`) calls `refreshTidy({ batch })`, so the 429 from `meal_planner/app/routes/cleanup.py:31-32` (`claude.spend_or_429`) is swallowed. The facts counterpart (`static/js/views/collections.js:160-182`) lets errors of the start propagate to the global error report.

## Fix idea
Only swallow errors while polling: `catch (e) { if (start) throw e; return; }` (an `e.offline` error on start then shows the usual offline message), or `.catch` in `startTidy` with `toast(e.message)`.
- Test in `meal_planner/tests/test_ui.py`: with the route answering 429 (limit set to 0 used / route stubbed), starting the tidy shows the German limit message in the toast.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
