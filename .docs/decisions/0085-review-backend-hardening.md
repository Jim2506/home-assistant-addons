# 0085: Review backend hardening: download limits, pinned addresses, short errors, pictures with the transaction

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0044](0044-security-boundaries.md) (security boundaries; accepted DNS rebinding), [0050](0050-claude-limits.md) (Claude limits), [0056](0056-ha-base-image-and-apparmor.md) (AppArmor), [0065](0065-complete-backups.md) (backup file), [0078](0078-recipe-servings-meal-prep-and-seasons.md) (meal prep); review [2026-12-22](../../.review/2026-12-22-review.md) findings SEC-6, SEC-9, SEC-10, SEC-11, BE-5, BE-6, BE-7, BE-8

## Context

The review left these backend and security points open:

- **No total time for a download** (SEC-6). `timeout=30` in `importer.safe_get` counts per read. A server sending a byte every 29 s kept an import thread busy for hours.
- **The container's permissions** (SEC-9): `map: share:ro`, AppArmor's `file,` and `network netlink raw`, root, and the Instagram session cookie in HA backups.
- **Raw error text reached users** (SEC-10). Examples: yt-dlp's stderr, `requests`' exception text ("HTTPSConnectionPool(host=…)"), "Unerwarteter Fehler: {e}" in `import_jobs.error`, and unexpected errors behind "Zeiten und Nährwerte …", "Zutaten aufräumen" and the product photos. No secrets, but internals, in English.
- **DNS rebinding** (SEC-11). `check_public` resolved the host, then `requests` resolved it again. 0044 accepted this.
- **A restore that fails partway** (BE-5):
  - The rows rolled back, but recipe and product pictures written in the transaction stayed as files.
  - `store_product_image` and the tracker's `store_recipe_image` wrote the file in place, so a reader could see half a picture.
- **`spend()` held its global lock during a SQLite write** (BE-6). That is up to the 15 s busy timeout, and every person's Claude calls queued behind it.
- **A leftover day could be moved before its cook day** (BE-7).
- **Data model points** (BE-8): missing indexes, collections referenced by name, ingredients as JSON.

## Decision

- **Downloads take at most 60 s in all** (`importer.DOWNLOAD_S`).
  - `safe_get` checks the time since the first request while it reads the body.
  - Past the limit it gives up with "Die Seite lädt zu langsam.".
  - A slow thumbnail is left out, as before for errors.
- **Recipe pages and pictures are fetched from the checked address** (SEC-11).
  - `check_public` returns the addresses it approved.
  - `pinned_get` sends the request through a `PinnedAdapter`. Its connection classes swap urllib3's `_dns_host` for the approved address only while the socket opens. The Host header, SNI and the certificate check keep the host name.
  - The addresses are tried in the order the system resolver gave them, as a normal connection does (IPv6, then IPv4). A dead one falls through to the next.
  - **Through a proxy** (`HTTPS_PROXY`), requests uses its proxy manager, which is not pinned: the proxy resolves the name, as before.
  - **Relies on a private name:** `_dns_host` is not part of urllib3's API. urllib3 is pinned in the lock files. `test_the_checked_address_is_the_one_connected_to` connects to a host name that has no DNS entry, through a local server, so an update that changes the attribute fails the tests.
- **Users see short German errors; details go to the log** (SEC-10).
  - **`claude.error_text(e, log)`** (shared) gives:
    - the API's errors, in German, as before;
    - the app's own messages (German `RuntimeError`s) as they are;
    - for anything else, "Unerwarteter Fehler. Die Einzelheiten stehen im Protokoll des Add-ons.", with the exception logged.
  - **Where it is used:** imports (`import_jobs.error` and the synchronous import), the background runs' `error`, the batches' result, and the routes for "Zeiten und Nährwerte", "Zutaten aufräumen" and the product photos and estimates in both add-ons.
  - **Instagram** (`importer.caption_error`): the tools' messages are logged. The user gets one of these:
    - "Instagram-Login abgelaufen …";
    - "{cookie note}. Abruf ohne Login fehlgeschlagen.";
    - "Instagram verlangt einen Login. …";
    - "Der Beitrag hat keinen Beschreibungstext mit Rezept …" (every method got too short a text);
    - "Der Instagram-Beitrag konnte nicht abgerufen werden …".
  - **Web pages** (`importer.page_error`): "Seite nicht abrufbar:" followed by the HTTP status, "antwortet nicht rechtzeitig" or "nicht erreichbar".
  - **Open Food Facts** (shared `off.py`): "Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen.".
- **Pictures are written whole and go with their transaction** (BE-5).
  - `product_data.write_picture(path, data)` (shared) writes a temp file in the same folder and `os.replace`s it. Every picture write uses it:
    - recipe photo, import thumbnail and restore in the Essensplaner;
    - product pictures in both add-ons;
    - recipe pictures in the tracker.
  - A file that was not there before and is written inside a `tx()` is registered with **`db.on_rollback(fn)`** (shared). `tx()` runs these when it rolls back. A savepoint that is released hands them to the outer transaction; one that rolls back runs its own. A failing undo is logged and doesn't hide the original error.
  - A picture that replaced an existing file stays replaced: its row still points to it.
  - **Not changed:** the Essensplaner's restore still sends products to the Ernährungstagebuch before its own transaction, so a refusal there changes nothing here (review MP-3). If the local part fails afterwards, the products stay in the tracker without links. A second restore finds them (same EAN, or name and brand) and adds the links, so a retry repairs it.
- **`spend()` locks only the minute's window** (BE-6).
  - Under the lock it checks the window and takes a slot. The day's count is then the immediate SQLite transaction, outside the lock.
  - If the day's limit refuses, or the write fails, the slot is given back.
  - Taking the slot before the write keeps two calls at once from both getting the last one.
- **Leftovers stay on or after their cook day** (BE-7).
  - Moving a leftover day before its cook day, or the cook day after one of its leftover days, answers 409:
    - "Reste können nicht vor ihrem Kochtag liegen."
    - "Der Kochtag kann nicht nach seinen Resten liegen. Zuerst die Reste-Tage verschieben."
  - The same day is allowed (lunch, then dinner).
  - Only a real move is checked: the edit sheet always sends the day it shows, so older data with a leftover before its cook day can still be edited.
  - Planning one leftover day (`leftover_of`) before its cook day answers 409 too.
- **Indexes** (BE-8). A new Essensplaner migration adds `shopping_recipes(recipe_id)` and `plan(leftover_of)`:
  - deleting or tidying a recipe looks up its list entries;
  - the week view sums each cook day's leftover days in a subquery per entry.
  - `shopping_recipes.plan_id` is `UNIQUE`, so it has an index already.
- **Not changed** (BE-8):
  - **The tracker's `entries.plan_id`:** every lookup is per person and not deleted, and the partial unique index `entries_plan(person_id, plan_id)` serves them (checked with `EXPLAIN QUERY PLAN`). No tracker migration.
  - **Collections by name and ingredients as JSON:** a change would touch most of the Essensplaner for no gain at household scale (a few hundred recipes).
- **Container permissions** (SEC-9): no change. These stay open:
  - **`map: share:ro` stays.** The `instagram_cookies` option takes any path, and DOCS.md names `/share/instagram_cookies.txt` as its example. Setups from before `addon_config` keep the file there. Dropping the map would break their login without a word.
  - **AppArmor stays as in 0056.**
    - `file,` covers `/data`, the pictures, Python's packages and the Essensplaner's yt-dlp update writing to site-packages.
    - `network netlink raw` may be needed by the resolver and by interface lookups in musl and Python.
    - Neither can be narrowed safely without testing on a real HA, which this batch can't do. A too-narrow profile stops the add-on from starting.
  - **Root** stays, for the reasons in 0056.
  - **The Instagram session in backups** is intended. `/data/instagram_session.txt` (0600) is written from the add-on option, and HA backs up the options as well. A restored backup keeps the login.

## Consequences

- An import can't be held by a slow server for longer than about a minute and a half: 60 s, plus the last read's own 30 s timeout.
- A host name that answers the check with a public address and the request with an internal one now reaches the public one. The rebinding window from 0044 is closed for direct connections.
- Error texts in the UI and in `import_jobs` are German and short. Finding the cause now means reading the add-on's log, which the messages say.
- A failed restore leaves neither rows nor new picture files.
- Pictures are never seen half-written. The temp files are created 0600; the app reads them as root, as all files.
- Claude calls of different people no longer wait for each other's usage write. The daily limit is still exact: the SQLite write lock orders the writes.
- The planner refuses moves that would put leftovers before their cook day. The UI shows the server's message.
- Essensplaner 0.42.1 migrates its database (one step: two indexes). The tracker's schema is unchanged.
- Still open from the review: SEC-4, ARCH-2 and the frontend findings FE-7 to FE-19.
