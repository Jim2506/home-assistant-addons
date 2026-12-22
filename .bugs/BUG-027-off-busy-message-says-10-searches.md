# BUG-027 — Open Food Facts limit message says „10 Suchen pro Minute“ when the automatic cap of 6 is hit

- **Add-on:** both (shared `app/off.py`)
- **Severity:** low
- **Status:** not a bug? (the text is wrong, but no user sees it: the tracker replaces every 429 of the search with its own text, and the Essensplaner never searches Open Food Facts by name)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-ADD-018 (in .tests/ernaehrungstagebuch/04-adding-food.md)

## What happens
When the searches the app starts by itself (after a pause in typing) reach their cap of 6 a minute, `GET api/products/off?auto=1` answers 429 with „Open Food Facts erlaubt nur 10 Suchen pro Minute. Bitte in N s noch einmal versuchen.“ The number is the overall limit, not the cap that was hit. In the tracker the user sees „Open Food Facts: gerade zu viele Suchen.“ with the „Bei Open Food Facts suchen“ chip, which is correct (a tap may still go).

## Steps to reproduce
1. API: call `GET api/products/off?text=<n>&auto=1` with 7 different texts within a minute.
2. The 7th answers 429 with „… 10 Suchen pro Minute …“.

## Expected
If the message is shown anywhere, it says what happened, e.g. „Gerade zu viele automatische Suchen. Bitte tippen, um zu suchen.“

## Cause
`shared/app/off.py:58-61` (same in `meal_planner/app/off.py` and `nutrition_tracker/app/off.py`):
```python
if len(sent) >= (limit or PER_MINUTE[kind]):
    wait = max(1, round(60 - (now - sent[0])))
    raise Busy(f"Open Food Facts erlaubt nur {PER_MINUTE[kind]} "
```
The `limit` passed for automatic searches (`AUTO_SEARCHES = 6`, `off.py:35`, via `search_off`, `off.py:176-181`) is not used in the text. Not visible: `nutrition_tracker/app/static/js/views/add.js:214` shows `'Open Food Facts: gerade zu viele Suchen.'` for any 429; the Essensplaner has no route that calls `search_off`. `tests/test_off.py:160` asserts the text only for the overall limit.

## Fix idea
Low priority. In `cached`, word the auto case differently (`if limit: raise Busy("Gerade zu viele automatische Suchen bei Open Food Facts. Bitte tippen, um zu suchen.")`). Edit in `shared/app/off.py`, run `python tools/sync_shared.py`; test in `shared/tests/test_off.py` (`test_searches_the_app_starts_leave_some_for_a_tap` checks the message). As a shipped shared file, the change bumps the patch version of both add-ons with CHANGELOG entries; fine to bundle with another fix since users don't see it.
