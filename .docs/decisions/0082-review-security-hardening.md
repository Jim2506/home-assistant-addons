# 0082: Review hardening: JPEG-only picture proxies, private recipe pictures, size limits, CSP

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0044](0044-security-boundaries.md) (security boundaries), [0042](0042-tracker-essensplaner-link.md) (the link), [0075](0075-limits-worked-off.md) (recipe pictures in the tracker); review [2026-12-22](../../.review/2026-12-22-review.md) findings SEC-2, SEC-3, SEC-5, SEC-7, SEC-8

## Context

Both apps run in an ingress iframe on Home Assistant's own origin. Script that gets into one of their pages acts with the viewer's HA session, so the review looked for ways content could get there or data could leak:

- **The picture proxies passed the partner's answer on as it came.** `tracker/thumbs/{name}` and `planner/thumbs/{name}` copied the other add-on's `Content-Type`. Their name pattern allowed `..`, so the other's `index.html` came back as `text/html` (SEC-2).
- **Pictures of private tracker recipes were open to every HA user.** `thumbs/r<id>.jpg` came from the open picture folder, and the ids are sequential (SEC-3).
- **No request body had a size limit.** FastAPI reads a JSON body whole before it checks it, so one big request could take the add-on's memory (SEC-5).
- **The import link was not checked.** A pasted text with `url: "javascript:…"` kept that link as the recipe's source. The UI shows only `http(s)` links, so nothing ran (SEC-7).
- **No CSP and no `nosniff`** (SEC-8).

## Decision

- **The picture proxies pass on only JPEGs.** `link.Partner.picture(name)` (shared) returns the other's picture only if its answer is OK and starts with the JPEG magic bytes. The routes always answer `image/jpeg`. Names must match `link.PICTURE_NAME`: `12.jpg`, `p7.jpg` or `r3.jpg`, nothing else.
- **A tracker recipe's picture goes through a route.** `GET thumbs/r{id}.jpg` comes before the open folder. It answers only someone who sees the recipe (own, shared with them, shared with all) or has a diary entry with that picture: a recipe that is no longer shared keeps its picture in the diary of those who ate it. Others get 404. Product pictures stay in the open folder, as products are shared.
- **Every request body has a limit.** The app's `max_body_size` (FastAPI 0.168) is 32 MB; the restore (`POST api/backup`) allows 256 MB. The limit is checked against `Content-Length` and counted while a body arrives, so a chunked body can't get past it. Its 413 comes from the framework in English; the shared `api.js` shows it as "Das ist zu groß für das Add-on.". The Essensplaner's photo upload keeps its own 5 MB check.
- **Import links must be `http(s)`**, as source links already were (`models.http_link`).
- **Every answer carries a CSP and `nosniff`** (`guard.SecurityHeaders`, shared, the outermost middleware):
  - `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://*.openfoodfacts.org; media-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'`.
  - Styles stay `unsafe-inline`: the templates set widths and hues in `style` attributes. Script stays strict, since there are no inline scripts or handlers.
  - Open Food Facts pictures show before a product is saved.
  - The browser tests fail on any CSP violation in the console. Their `wait_for_function` predicates are functions, as a bare expression is `eval`ed, which the CSP refuses.
- **New shared file** `app/guard.py`, with `tests/test_guard.py`.

## Consequences

- A partner that answers with a page, or is broken, can no longer get HTML under the HA origin through the proxies.
- Pictures of private recipes stay private. A diary entry keeps its picture for the person who ate it.
- A request over its limit fails at once with 413, instead of being read into memory. A backup over 256 MB can't be restored; a typical one is a few MB to a few dozen.
- The framework's 413 is sent outside our middlewares and has no CSP header; it is plain text.
- New external picture sources, inline scripts or `eval` now need the CSP to change.
- Still open from the review: SEC-4, SEC-6 and SEC-9 to SEC-11, the UI unification (UX-1 to UX-16), the code health items (ARCH-1 to ARCH-5) and the rest of the frontend and backend findings.
