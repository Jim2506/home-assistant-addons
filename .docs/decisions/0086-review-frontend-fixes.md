# 0086: Review frontend fixes: the person checked before the offline copy, measurements offline, safer queues

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0041](0041-tracker-offline.md) (the tracker offline), [0045](0045-data-integrity.md) (data integrity, entry conflicts), [0010](0010-offline-shopping-list.md) (the offline shopping list), [0081](0081-review-bug-fixes.md) (the first review fixes); review [2026-12-22](../../.review/2026-12-22-review.md) findings SEC-4, FE-7 to FE-15, FE-19

## Context

The review's frontend findings that were left after 0081 to 0084:

- **A shared phone could send one person's changes as another (SEC-4).** The tracker keeps its data per HA user, but it learned the person from `profile()`, which shows the copy on the phone after 1.5 s. With a slow answer, Anna's queued changes went out with Ben's session and landed in his diary, and Ben saw Anna's copy.
- **A measurement entered offline didn't show (FE-7).** The Bericht reads the cached report; only a notice listed the waiting values.
- **Smaller gaps in the queues and views (FE-8 to FE-15):** an update skipped under an open sheet was never drawn; a restore the server skipped stayed on the phone; failed requests left buttons disabled or the heart in the wrong state, and a failed `api/tracker` hid "Gegessen" until reload; `sent` was counted before the request, so a stale fetch could pass; two tabs removed queued changes by position; the cooking mode's `close` listener came after an await; the shopping poll redrew rows during the 600 ms check delay; a second `ask()` left the first one's promise open; an expired ingress session (401) looked like a dead spot forever.
- **`esc()` didn't escape `'` (FE-19).**

## Decision

- **The tracker asks Home Assistant whose phone it is first (SEC-4).** `store.js` fetches the profile once per page load (an HA session is one user). Until it answered:
  - nothing is sent: `flush()` waits for it;
  - views wait for it while Home Assistant is reachable; if it can't be asked (offline), they show the last person's copy, as before;
  - changes made meanwhile carry the page's tag, and go to the person the profile names.
  - Every queued change and parked barcode carries its `owner`; `flush()` sends only the person's own (changes from before this version have none and count as the key's person).
  - Once the person is known, the cached reads of every other person are removed from `localStorage`. Their `queue` and `parked` stay, so their offline changes go out when they open the app again.
  - The cost: the first page waits for the profile instead of at most 1.5 s. The page itself comes from Home Assistant, so at start it is reachable and the profile is one small request.
- **The Bericht shows waiting measurements (FE-7).** `store.withWaiting(report, queue, startWeight)` lays the queued PUTs and DELETEs of the kind over the server's report: values, changes, latest, first, BMI, progress and the distances to start and target, computed as the server does. Waiting values are marked with the pending icon in the list; the "Noch nicht übertragen" notice stays. The server's report has only the period's values, the first and the latest, so a value deleted offline falls back to the latest one known on the phone, and a value before the period counts as the last one before it. The dead `try`/`catch` in `saveMeasureDialog` is gone; refusals reach `onRejected` as for entries.
- **Queues (FE-9, FE-11, FE-12):**
  - A bulk `restore` writes only the entries the server returned.
  - `sent` is counted after a request completes, as in the shopping store.
  - Each queued change has an id and is removed by it. Where the browser has Web Locks (HTTPS or localhost), one tab sends at a time (`nutrition_tracker.flush`).
- **Redraws (FE-8, FE-14):** the tracker's `app.js` remembers an update skipped under an open sheet and draws it when the sheet closes, however it closes. The shopping list doesn't redraw from the poll while a tick waits, and a row whose tick waits keeps it (checked, `.checking`) when the list is drawn for another reason.
- **Failure paths (FE-10):** `once()` for the Open Food Facts and BLS rows, the hearts (tracker amount form and recipe) and "Gegessen?" in the planner; the heart changes only after the server answered. "Speichern" of a product or tracker recipe, "Fotos auslesen" and the Essensplaner's "Zeiten und Nährwerte ermitteln" are enabled again before an offline error is reported. `trackerLinked()` forgets a failed request, so it asks again next time. `aria-pressed` of the heart is `"false"` instead of empty when off.
- **Cooking mode (FE-13):** the `close` listener is added before the wake lock is asked for, and `letSleep()` removes it. A lock granted after the cooking mode ended is released at once; the video starts only while cooking.
- **`ask()` (FE-15):** a question asked while another is open replaces it in the same dialog and history entry; the first resolves `false`, as if cancelled.
- **Expired session (FE-15):** a 401 still counts as offline (queues keep their changes, the page shows its copy), and the shared `api.js` also shows "Die Sitzung ist abgelaufen." with "Neu laden", at most once a minute, like the update notice.
- **`esc()` escapes `'` as `&#39;` (FE-19).**

## Consequences

- One person's offline changes can no longer be sent with another person's session, and another person's diary doesn't stay readable on a shared phone. Changes made before the person was ever known on a page (offline from the start) go to the person that page turns out to be.
- A weight entered in a dead spot looks the same as one sent, apart from the pending mark.
- Changed shared files: `api.js`, `format.js`, `product-form.js`, `ui.js` (both add-ons).
- Not tested in a browser: FE-11 (a race between a fetch and a send; the counting moved after the request).
- Still open from the review: ARCH-2 and FE-18 (the backend findings went with [0085](0085-review-backend-hardening.md)).
