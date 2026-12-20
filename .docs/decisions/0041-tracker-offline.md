# 0041: Tracker phase 4: data on the phone, queued changes

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0010](0010-offline-shopping-list.md) (the Essensplaner's offline shopping list), phase 4 of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- Food is entered where it is eaten: canteen, train, cellar. Reception is often poor. The diary has to keep working there, including the sums, the week strip and search.
- As in 0010, the page comes through HA's ingress inside the HA frontend: it can't be opened without HA, and a service worker is not an option. What can be done is keep an **open** app working and keep unsent changes across a reload.
- Entry ids are made on the phone and every diary request is idempotent (0038), so requests can be queued as they are.

## Decision

- **One module, `store.js`**, keeps the data in `localStorage`, under a key with the person id (a phone may be shared by two HA users):
  - **Entries by day** from `GET api/entries?from=&to=` (new; at most 92 days). At start the last 14 days are loaded, and each view loads the week of the shown day. Days older than 62 days are dropped from the phone.
  - **Cached reads** (`cached(path)`): profile, products (full list), recipes, favourites, recent items per slot, the report. A view gets fresh data if HA answers within 1,5 s, else the copy; fresh data arriving later re-renders the view (unless a dialog is open).
  - **Queue of changes**: each has the request (`path`, `method`, `body`) and its **effects** on the entries (`{set: entry}` or `{remove: id}`). Views show the server copy with the effects of all unsent changes, so the app looks the same online and offline. Changes are sent in order in the background; after a change is accepted, its effects are written into the server copy. A change the server refuses is dropped (its effect disappears) with the toast "Nicht gespeichert: …". A fetch that raced with a send is repeated, as in 0010.
- **The diary, Übersicht and week strip are computed on the phone** (sums per slot, day and week) from that copy instead of `api/diary` and `api/week`, which stay for the API and later HA sensors. The values of a new or changed entry are computed with the server's rules (grams from the unit, values from the copied basis, rounded to 0,1).
- **Offline works:** entering (search, favourites, recipes, recent items, "+", quick entry), changing, moving, copying, deleting with undo, copying from another day that is on the phone, and measurements (queued; the Bericht lists the values not sent yet instead of recomputing the report).
- **Online only** (error toast "Keine Verbindung zu Home Assistant"): Open Food Facts search, estimating, reading photos, creating and changing products and recipes, sharing, favourites, profile changes.
- **Unknown barcodes offline:** a barcode not among the products on the phone is **parked** with amount (g), day, time and slot, and shown in its slot as "Unbekanntes Produkt (EAN …)". Back online, the app saves it from Open Food Facts (`POST api/products/off`) and enters it with the parked id. If Open Food Facts doesn't know it, the row says so and opens the photo/by-hand product form; saving enters it. Parked barcodes can be discarded (with undo).
- **Status line** on top of every view: "Offline. Einträge werden auf dem Handy gespeichert (n Änderungen warten)" or "n Änderungen werden übertragen …". Entries not sent yet show a clock.
- **Sync:** right after each change, every 15 s while offline or something waits, on the browser's `online` event and when the app comes back to the foreground. Offline, a request to `api/profile` checks whether HA is back.

## Consequences

- Conflicts between two phones of the same person are last-write-wins per request in the order they reach the server. Entries have their own ids, so two phones adding food never collide.
- A change whose response is lost is sent again; all diary requests and measurement `PUT`s are idempotent, so nothing doubles (unlike the Essensplaner's "add item").
- The days on the phone are what was loaded: a day never opened online and older than two weeks shows "Dieser Tag ist nicht auf dem Handy gespeichert".
- The Bericht isn't recomputed offline; it shows the values waiting to be sent instead.
- `localStorage` holds about 5 MB per origin; two months of entries with their copied values stay well below that. If it is full, the app still works online (the copy isn't updated).
