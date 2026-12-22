# 0089: The add-on's own 502, 503 and 504 are errors, not "offline"

- **Status:** accepted
- **Date:** 2026-12-23
- **Supersedes in part:** [0010](0010-offline-shopping-list.md) (connection detection); **context of:** [0041](0041-tracker-offline.md), [0081](0081-review-bug-fixes.md) (queues retry), [0057](0057-data-at-the-boundaries.md) (German 502s from the partner)

## Context

Decision 0010 counted the statuses 401, 502, 503 and 504 as "offline", meaning they came from HA's proxy or session. The add-ons send 502 themselves when a service behind them fails: Claude, Open Food Facts, or the other add-on (0057). Each of these answers has a German message. The shared `api.js` turned all of them into "Keine Verbindung zu Home Assistant":

- the message was lost: a page showed „Keine Verbindung“ instead of „Der Essensplaner ist gerade nicht erreichbar.“;
- the tracker showed "Offline" while Home Assistant was reachable;
- the tracker marked a barcode scanned offline as unknown when Open Food Facts was down.

Found while writing the manual test cases (`.tests/README.md`, finding 1).

## Decision

- **Who answered tells the two apart.** Every answer under `api/` from the add-on carries `X-Addon-Version` (the middleware in `main.py`); HA's proxy errors don't. In `api.js`, a 502, 503 or 504 with that header is an ordinary error with the add-on's message and `unavailable = true`. Without the header it stays "offline", and 401 always does.
- **Waiting changes keep waiting.** In the offline queues (`store.js`, `shopping-store.js`), an `unavailable` error keeps the change and stops this flush, as "offline" did, but the app stays online and no try is used up. The service behind the add-on is expected back (an add-on update, Open Food Facts down). Other server errors keep the `RETRIES` limit from 0081.
- **Parked barcodes** wait for the next sync when Open Food Facts is unavailable, instead of being marked unknown.
- The server keeps answering 502: the status is right, and the API and its tests stay as they are.

## Consequences

- Pages, the scan dialog and the Open Food Facts search show the add-on's German message.
- A change that keeps meeting an unavailable service blocks the changes behind it until the service is back, as before. The difference is that the status line shows them as waiting instead of "Offline".
