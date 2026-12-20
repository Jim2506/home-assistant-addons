# 0053: No waiting behind the other add-on; backend robustness fixes

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0018](0018-share-import.md) (share import), [0033](0033-times-nutrition-cooking-fixes.md) (filling in times and nutrition), [0042](0042-tracker-essensplaner-link.md) (the link and the product move), the review of 2026-12-20 (MP-5, MP-6, MP-7, MP-9, MP-10, MP-11, MP-15, NT-10)

## Context

With a slow but running Ernährungstagebuch, the Essensplaner's read paths waited on it, and requests queued up behind locks. The read paths affected were opening a recipe, the facts poll every 3 s, and the plan sensors. Three things were held up:

- **The Supervisor:** `Partner.address()` asked the Supervisor (two calls of up to 5 s each) while holding its lock, so every caller waited behind the one asking.
- **The product move:** `known_values()` called `in_tracker()`, which could run the one-off product move. The move uploads every product photo (60 s per batch) under `move_lock`.
- **The product list:** `TrackerProducts.get()` made its HTTP call (up to 10 s) under its lock.

The review also found smaller gaps:

- **The facts poll** scanned every recipe on each call, during a run as well.
- **The plan sensors** built each recipe's nutrition only to read its ingredients.
- **A recipe's own photo** was read whole on the event loop before the size check.
- **Sharing a link twice** created two recipes.
- **A share notification** was lost when HA reconnected during the import.
- **Import threads** were kept for the life of the process.
- **The to-do sync** cleared its wake-up signal after the sync, so a change made during the sync waited up to 15 s.
- **A broken `options.json`** fell back to the defaults without a log line.
- **An HTML answer from the Essensplaner** became a 500 in the tracker.

## Decision

- **No HTTP under a lock:**
  - `link.Partner.address()` (shared): one caller asks the Supervisor at a time, outside the state lock (an `asking` lock). The others get the last answer meanwhile. Only callers before the first answer, and `fresh=True` (a caller IP to check again), wait.
  - `TrackerProducts.get()` works the same way. A `changed()` during a call marks that answer as old, so the next `get()` asks again.
- **The move is off the read paths:**
  - `in_tracker(move=False)` only reads the state, and `known_values()` uses it. Until the move is done, recipe nutrition uses the own products, as before the move.
  - The move runs in a thread 30 s after startup (the tracker may start later), and from the product endpoints as before.
- **The facts poll:** `GET api/facts` scans the recipes only when no run is going. During a run, `missing` is `total − done`.
- **The plan sensors:** `plan_of_day` reads the day's ingredients in one query, without nutrition.
- **A recipe's own photo:** the body is read in pieces and cut off at 5 MB (also without `Content-Length`). The database and the file are written in a worker thread.
- **Shared links:**
  - `run_shared` checks `find_duplicate` first and answers `duplicate`, without a job and without a Claude action. The notification says "Rezept „…“ ist schon gespeichert."
  - Notifications go over the current connection. Without one, they wait and are sent after the next login.
- **Small fixes:**
  - **Import threads:** only running ones are kept.
  - **To-do sync:** the wake-up signal is cleared before the sync.
  - **Options:** `config.read_options()` in both add-ons logs a warning for an unreadable file or one without an object, and starts with the defaults.
  - **The tracker's planner calls:** `planner_json()` turns an answer that isn't JSON into a German 502, and an error page into the plain German refusal.

## Consequences

- A slow partner add-on now costs one waiting request a minute, not every request. Recipes and sensors never wait for the product move.
- Right after a start, while the move hasn't run yet, recipe nutrition uses the own products for up to 30 s. After a restore, it does so until the next start or a visit to the products page.
- The facts banner counts down from the run's total during a run, so recipes that fail still count as missing.
- A notification can arrive later, after HA is back, instead of being lost.
