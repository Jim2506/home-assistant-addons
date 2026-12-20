# 0044: Security at the boundaries: ingress only, safe fetching, cleaned model output

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0038](0038-tracker-foundation-and-diary.md) (persons from ingress headers), [0042](0042-tracker-essensplaner-link.md) (the link between the add-ons), [0008](0008-web-page-import.md) (web page import), [0014](0014-tool-call-not-forced.md) (the tool call is not forced)

## Context

A review of both add-ons (2026-12-20) found gaps at their boundaries:

- **Other containers:** both apps listen on `0.0.0.0` inside the internal network, so every other add-on can reach them directly, outside ingress. They trust the `X-Remote-User-*` headers, which only the Supervisor should set. Such a caller could read and change anyone's diary, or switch on someone's sensors. Only `api/link/...` checked the caller.
- **Server-side requests:** the Essensplaner fetched any recipe link and the thumbnail URL found in the page, following redirects, also to internal addresses (HA itself, other add-ons, the router). The response of the thumbnail was stored and served under `thumbs/`, so it could be read back. Neither download had a size limit.
- **Product pictures:** the host check accepted any host ending in `openfoodfacts.org` (`evilopenfoodfacts.org`) and followed redirects.
- **Model output:** the recipe tool's schema is a hint, not a guarantee (the call isn't forced, 0014). One ingredient with `name: null` or `amount: "1/2"` was stored as is and made every request that rebuilds the shopping list fail.

## Decision

- **Only ingress inside HA:** a middleware (`only_ingress`, rule in `link.Partner.admits`, the same file in both add-ons) answers 403 "Nur über Home Assistant erreichbar." to every request that doesn't come from the Supervisor's address `172.30.32.2` when `SUPERVISOR_TOKEN` is set. The other add-on may call `api/link/...` (as before) and `thumbs/...` (pictures it shows). Outside HA (development, tests) everything stays open. An unknown caller makes `calls_from` ask the Supervisor again at most every 5 s, so probing can't keep it busy.
- **Safe fetching of links from outside** (`importer.safe_get`): only http(s); the host is resolved and every address must be public (`ipaddress.is_global`), otherwise "Der Link zeigt auf eine Adresse im eigenen Netz, die wird nicht abgerufen."; redirects are followed by hand (at most 5), each one checked the same way; the body is read as a stream up to 5 MB. Used for recipe pages, Instagram pages read directly and thumbnails. yt-dlp and instaloader only fetch Instagram and are left as they are.
- **Thumbnails** (`importer.fetch_image`) are stored only if they are pictures (JPEG, PNG, GIF or WebP by their first bytes); anything else, and any failure, gives a recipe without picture.
- **Open Food Facts pictures** (`off_image`, both add-ons): host equal to or a subdomain of `openfoodfacts.org` / `openfoodfacts.net`, no redirects, at most 5 MB, JPEG.
- **Model output is cleaned before it is stored** (`importer.clean_recipe`): ingredients without a name are dropped with a warning; amounts become numbers ("1,5", "1/2" and "1 1/2" are understood) or empty; units and categories outside the lists become empty or "Sonstiges"; texts are cut to the limits of the editor's models; steps keep only texts; servings outside 1 to 100 become unknown. No usable ingredient is the existing error "keine Zutaten erkannt". The estimates of ingredient values skip entries of the wrong shape.
- **Smaller limits:** the Anthropic client has a timeout of 180 s; a shopping item name at most 200 characters, a unit in a check-off request too; backup lists have maximum lengths.
- **Tests:** the test setup blocks the network at the transport (`requests`' adapter) and socket level, not per function; the clients of the tests come from the ingress address. New tests in `tests/test_security.py` of both add-ons cover callers from other addresses, internal links and redirects, oversized and non-picture downloads, and odd model answers.

## Consequences

- Requests from other add-ons, scripts or `curl` on the internal network are refused inside HA. Anything that should reach an add-on from outside the browser needs its own route, as `api/link/...` does.
- A recipe page on a local address (a self-hosted recipe site in the home network) can't be imported by link any more; pasting the text still works.
- Between the check of an address and the request, a host name could resolve differently (DNS rebinding). That needs a name server under an attacker's control and an HA user importing the link; accepted.
- An odd model answer now gives a recipe with fewer or emptier ingredients and a warning instead of an error later on.
