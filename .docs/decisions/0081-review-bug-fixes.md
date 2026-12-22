# 0081: Review fixes: offline queues retry, general foods kept up to date, no lock during partner calls

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0041](0041-tracker-offline.md) and [0010](0010-offline-shopping-list.md) (offline queues), [0063](0063-internals.md) (nested transactions), [0079](0079-general-foods-merged-search-and-unlinked-ingredients.md) (general foods), [0042](0042-tracker-essensplaner-link.md) (the link), [0044](0044-security-boundaries.md) (security boundaries); review [2026-12-22](../../.review/2026-12-22-review.md) findings FE-1 to FE-6, FE-10 (in part), BE-1 to BE-4, SEC-1

## Context

The review of 2026-12-22 found bugs that users can hit:

- **The offline queues dropped a change on any server error.** Only 401, 502, 503 and 504 counted as "offline". A 500 from a briefly locked database deleted a diary entry or a check-off for good (FE-1).
- **Saving a recipe gave up after 8 s.** Saving asks Claude for the categories of new ingredient names. After the short timeout the app said "Keine Verbindung", and a second tap saved the recipe twice. Tidying the ingredients had the same timeout (FE-2).
- **A page left open overnight kept yesterday.** The day and week shown were set when the page loaded. The Companion app keeps pages open, so the diary showed yesterday and entries went there (FE-3).
- **Double taps** planned, copied a week or recorded "Gegessen" twice (FE-4).
- **Late answers in the tracker** filled the wrong place: the copy dialog showed one day but copied another (FE-5); a slow tab of the add dialog filled the list under the other tab (FE-6).
- **The general foods could only change for new installations.** A migration seeded them from the current `foods.json`, so a later correction (the BLS erratum) reached only new installations. The released migration would also have changed what it does with every new `foods.json` (BE-1).
- **A nested `tx()` could commit on its own** if the outer block had only read so far (BE-2).
- **The tracker held its write lock while it asked the Essensplaner for a recipe.** That call may come back to the tracker, and every other writer waited (BE-3).
- **Inside HA, a request without user headers went to the shared person "Ich"**, which would merge every diary (BE-4).
- **yt-dlp ran with the Supervisor token and the Anthropic key in its environment.** It updates itself at runtime, so a bad release could have used them (SEC-1).

## Decision

- **Offline queues retry server errors.**
  - The shared `api.js` exports `refused(e)`: only 400, 403, 404, 409, 410, 413 and 422 mean the server refused the change for good.
  - Every other error keeps the change at the head of the queue and stops the flush. Examples: 5xx, 408, 429, or an answer that isn't JSON. The next sync tries again. After `RETRIES` (5) failed tries the change is given up, so one broken change can't block the queue forever.
  - A dropped change is now announced on the shopping list too ("Nicht gespeichert (…)"), as the tracker already did.
  - An error without a German detail reads "Fehler im Add-on (500)" instead of a bare number.
- **Calls that wait for Claude use the model's timeout.** Saving and tidying a recipe pass `MODEL_MS` (90 s), as reading package photos does.
- **The day and week move on.** When the date changes, the tracker moves the diary to the new day and the Essensplaner moves the planner to the new week, but only if they showed the old today or this week. They check every 15 s or 60 s, and when the page becomes visible. A day chosen on purpose stays.
- **`once(el, fn)` in the shared `ui.js`** runs an action with its button disabled. A second tap does nothing until the answer is there. It is used for planning, copying a week and "Gegessen".
- **Late answers are dropped.** The add dialog numbers each `showResults()` call and ignores answers for an older one. The copy dialog checks that the day is still the one picked. A failed Open Food Facts search offline no longer leaves its spinner.
- **The general foods are kept up to date at every start, outside the migrations** (`catalog.sync_foods`, run by `init_db`).
  - Each food in `foods.json` has a `key`: its BLS code, with `#2` for a second food of the same code (Cherrytomaten, Rote Zwiebel, Spitzpaprika). A key names a food for good.
  - A new table `foods_shipped` holds, per key, the product the food became and what it was when last shipped.
  - A food not shipped before is added, unless a product without EAN has its name, or a food picked in the BLS search has its code.
  - A food shipped before is updated only while its product is still exactly as shipped then. A product the household edited, renamed or deleted stays as the household left it.
  - Recipes follow an updated food as they follow an edited product (`catalog.recipes_follow`, moved out of the route). Diary entries keep their copies.
  - Products know their BLS code (`products.bls_code`), also when picked in the BLS search. A second pick of the same food finds the product by its code.
  - Migration 6 seeded the foods in 0.12.0, which was never released. It is replaced by adding the `bls_code` column.
- **A nested `tx()` begins a transaction** when the outer block has none open yet, so the inner savepoint can't commit on its own.
- **The tracker asks the Essensplaner before it takes the write lock.** `put_entry` fetches the recipe first and reads the entry again inside the transaction.
- **Inside HA, a request without user headers gets 403** ("Ohne angemeldeten Home-Assistant-Benutzer gibt es kein Tagebuch."). The exception is the Essensplaner's own calls under `api/link/`: they are allowed only from it, and its background fetch of the products comes without a user. Outside HA (local development) the local person "Ich" stays.
- **yt-dlp and pip run with a minimal environment** (`importer.tool_env()`). They get the path, home, locale, time zone, certificate and proxy variables, and no tokens or keys. The URL comes after `--`.

## Consequences

- A server error no longer loses a change. A change the server refuses still goes, with a message.
- Corrections and new foods in `foods.json` reach every installation at its next start. What the household changed stays. `tools/bls.py` must never change or reuse a food's key.
- The yt-dlp change narrows the risk; it doesn't remove it. yt-dlp still runs as root in the same container, and a malicious release could read the token from `/proc`. Real isolation (an unprivileged user, or a pinned release) stays open.
- Still open from the review: FE-7 (the report already lists measurements that wait), FE-8 to FE-19 except the parts above, the security hardening (SEC-2 to SEC-11), the UI unification (UX-1 to UX-16) and the code health items (ARCH-1 to ARCH-5).
