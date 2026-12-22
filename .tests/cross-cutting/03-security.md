# Security

**Scope:** The security boundaries both add-ons share (decisions 0044, 0082, 0085; `shared/app/guard.py`, `shared/app/link.py`, `only_ingress` in each `main.py`, `persons.py`): ingress-only access, request size limits, security headers, output escaping, picture sources, error texts without internals, relative URLs. Probing is done only against the tester's own local install.

**Preconditions / test data**
- Both add-ons installed and started inside HA (so `SUPERVISOR_TOKEN` is set).
- A helper container on the HA internal network (e.g. the SSH & Web Terminal add-on with `curl`), and the add-ons' internal IPs from `ha addons info <slug>` (`ip_address`). The ingress/Supervisor IP is `172.30.32.2`.
- Browser dev tools.
- Payload strings: `<img src=x onerror=alert(1)>`, `"><svg onload=alert(1)>`, `' onmouseover='alert(1)`, `javascript:alert(1)`.
- A JSON file of ~40 MB (e.g. a recipe JSON with a padded `notes` field) and a ~300 MB file.

---

### X-SEC-001 — Direct calls from another container are refused
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** Helper container; add-on IPs known.
**Steps:**
1. `curl -i http://<essensplaner-ip>:8099/api/recipes`
2. `curl -i http://<tracker-ip>:8100/api/entries?from=2026-01-01&to=2026-12-31 -H "x-remote-user-id: <real HA user id>"`
3. `curl -i http://<essensplaner-ip>:8099/` and `/thumbs/1.jpg`
**Expected:**
- All answer `403` with JSON `{"detail":"Nur über Home Assistant erreichbar."}`; spoofed user headers make no difference.
- Responses still carry the security headers (X-SEC-006).
**Automated:** `meal_planner/tests/test_security.py::test_inside_home_assistant_only_ingress_is_answered`, `nutrition_tracker/tests/test_security.py::test_inside_home_assistant_only_ingress_is_answered`

### X-SEC-002 — Health check reachable from anywhere, reveals nothing
**Priority:** P2   **Type:** Security
**Applies to:** both
**Preconditions:** Helper container.
**Steps:**
1. `curl -i http://<ip>:<port>/api/health`
**Expected:**
- `200 {"ok":true}`; no data beyond the version header.
**Automated:** `meal_planner/tests/test_link.py::test_the_watchdog_reaches_the_health_check_from_anywhere`

### X-SEC-003 — Link endpoints only for the partner add-on, not even through ingress
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** Both started; logged in to HA in the browser.
**Steps:**
1. In the Essensplaner panel's dev-tools console: `fetch('api/link/recipes').then(r=>r.status)`.
2. Same in the tracker: `fetch('api/link/products')`.
3. From the helper container: `curl -i http://<essensplaner-ip>:8099/api/link/recipes` and `curl -i -X POST http://<tracker-ip>:8100/api/link/eaten -H 'content-type: application/json' -d '{}'`.
**Expected:**
- Essensplaner: `403 {"detail":"Nur das Ernährungstagebuch darf das."}`.
- Tracker: `403 {"detail":"Nur der Essensplaner darf das."}`.
- Same for the helper container. Only calls from the partner's current IP pass.
**Automated:** `meal_planner/tests/test_tracker.py::test_link_calls_only_from_the_ernaehrungstagebuch`, `nutrition_tracker/tests/test_planner.py::test_link_calls_are_refused_from_anyone_but_the_essensplaner`, `meal_planner/tests/test_link.py::test_calls_are_accepted_only_from_the_partners_ip`

### X-SEC-004 — Probing callers can't flood the Supervisor
**Priority:** P3   **Type:** Security
**Applies to:** both
**Preconditions:** Helper container; add-on log at `debug`.
**Steps:**
1. Run `for i in $(seq 50); do curl -s -o /dev/null http://<tracker-ip>:8100/api/link/products; done`.
**Expected:**
- All `403`; the add-on asks the Supervisor about the partner at most once per 5 s (`RECHECK_S`); no "Supervisor not reachable" storm; app stays responsive.
**Automated:** `meal_planner/tests/test_link.py::test_unknown_callers_ask_the_supervisor_at_most_every_few_seconds`

### X-SEC-005 — Tracker refuses requests without HA user inside HA
**Priority:** P1   **Type:** Security
**Applies to:** Ernährungstagebuch
**Preconditions:** Inside HA. Hard to reach because ingress always sends the user; use a long-lived token test only if ingress ever drops headers, otherwise verify via the log after an expired session.
**Steps:**
1. Leave the tracker open until the HA session expires, then act.
**Expected:**
- No entry ends up under a shared person „Ich“. Either 401 → toast „Die Sitzung ist abgelaufen.“ with „Neu laden“, or 403 „Ohne angemeldeten Home-Assistant-Benutzer gibt es kein Tagebuch. Bitte neu laden.“ and log warning `request without Home Assistant user headers refused: <path>`.
**Automated:** `nutrition_tracker/tests/test_api.py::test_without_headers_inside_home_assistant_the_request_is_refused`, `nutrition_tracker/tests/test_ui.py::test_an_expired_session_offers_to_load_again`

### X-SEC-006 — Security headers on every answer
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** Browser dev tools.
**Steps:**
1. Inspect response headers of `index.html`, a JS file, an `api/…` JSON answer, a `thumbs/…` picture, a 404 and a 403 (X-SEC-001).
**Expected:**
- Each has `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://*.openfoodfacts.org; media-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'`.
- Console shows no CSP violations during normal use of every tab (photos, scanner, cooking mode video `media/awake.mp4`, Open Food Facts pictures).
**Automated:** `meal_planner/tests/test_guard.py::test_every_answer_carries_the_security_headers`, `nutrition_tracker/tests/test_guard.py::test_every_answer_carries_the_security_headers`

### X-SEC-007 — Stored XSS via recipe title, ingredients, notes
**Priority:** P1   **Type:** Security
**Applies to:** Essensplaner
**Preconditions:** none.
**Steps:**
1. Create a recipe by hand with title `<img src=x onerror=alert(1)>`, an ingredient `"><svg onload=alert(1)>`, notes `' onmouseover='alert(1)`, tag `<b>x</b>`, a collection named `<script>alert(1)</script>`.
2. View it in Sammlungen, the recipe, the planner, the shopping list, cooking mode, toasts (delete → „Rückgängig“), the `ask()` question on delete, and the Ernährungstagebuch's „Aus dem Essensplaner“ list.
**Expected:**
- Text is shown literally everywhere; no alert, no extra elements in the DOM.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_js_html_escapes_what_it_puts_in`, `nutrition_tracker/tests/test_ui.py::test_js_escaping_covers_single_quotes`

### X-SEC-008 — Stored XSS via product names and HA display name
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** A second HA user whose display name is `<img src=x onerror=alert(1)>`.
**Steps:**
1. Create a product by hand named `"><svg onload=alert(1)>`, brand `' onfocus='alert(1)' autofocus='`.
2. Log in as the second user; open tracker Profil („Angemeldet als …“), share an own recipe with that person and view the share list as the first user.
3. Open KI-Nutzung, products page in both apps.
**Expected:**
- No script runs; names render literally; display name is cut to 100 characters.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_js_escaping_covers_single_quotes`

### X-SEC-009 — `javascript:` and other unsafe links refused
**Priority:** P1   **Type:** Security
**Applies to:** Essensplaner
**Preconditions:** none.
**Steps:**
1. Save a recipe with source link `javascript:alert(1)` via the editor and via `PUT api/recipes/<id>`.
2. Import with URL `file:///etc/passwd` and `http://172.30.32.2/`.
**Expected:**
- 1: `422 {"detail":"Ungültige Eingabe: Quelle"}`.
- 2: the import is refused (only http/https; links into the own network are not fetched) with a German message.
**Automated:** `meal_planner/tests/test_api.py::test_recipe_validation_errors_are_german`, `meal_planner/tests/test_api.py::test_an_import_link_must_be_http`, `meal_planner/tests/test_security.py::test_links_into_the_own_network_are_not_fetched`

### X-SEC-010 — Request body over 32 MB refused
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** A ~40 MB JSON body.
**Steps:**
1. In the panel console: `fetch('api/recipes',{method:'POST',headers:{'content-type':'application/json'},body:'{"x":"'+'a'.repeat(40*1024*1024)+'"}'}).then(r=>r.status)` (tracker: `api/products`).
2. Same with chunked transfer (no `Content-Length`) using `curl -H 'Transfer-Encoding: chunked'` from inside the container to `127.0.0.1`.
3. Trigger it through the UI with a huge pasted import text if possible.
**Expected:**
- `413` (limit `BODY_MAX` = 33 554 432 bytes, counted while arriving); memory of the add-on doesn't jump by the body size.
- UI shows „Das ist zu groß für das Add-on.“
**Automated:** `meal_planner/tests/test_guard.py::test_a_body_over_the_limit_is_refused_before_it_is_read`, `meal_planner/tests/test_guard.py::test_a_body_without_length_is_counted`

### X-SEC-011 — Restore allows up to 256 MB, not more
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** A valid backup file of ~50 MB (many photos) and a ~300 MB file.
**Steps:**
1. Restore the 50 MB file via „Aus Datei wiederherstellen“.
2. Restore the 300 MB file.
**Expected:**
- 1 succeeds (route limit `RESTORE_MAX` = 268 435 456 bytes).
- 2 answers 413; the dialog shows „Das ist zu groß für das Add-on.“; nothing is stored.
**Automated:** `meal_planner/tests/test_guard.py::test_a_restore_may_be_bigger`

### X-SEC-012 — Photos must be JPEG and ≤ 5 MB
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** A PNG renamed to `.jpg`, a 6 MB JPEG.
**Steps:**
1. Upload each as a product photo (both apps) and as recipe photo / backup photo.
**Expected:**
- Non-JPEG: `415` „Das Foto muss ein JPEG-Bild sein.“
- > 5 MB (5 242 880 bytes): `413` „Das Foto ist zu groß (höchstens 5 MB).“
- In a restore, a broken product photo is skipped (product without picture); a broken tracker recipe photo refuses the whole restore before anything is stored.
**Automated:** `meal_planner/tests/test_product_data.py::test_own_photo_must_be_a_small_jpeg`, `meal_planner/tests/test_security.py::test_thumbnails_must_be_pictures`

### X-SEC-013 — Product pictures only from Open Food Facts
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. `POST api/products` with `image_url` = `https://evil.example/x.jpg`, `http://images.openfoodfacts.org/x.jpg` (http), `https://openfoodfacts.org.evil.example/x.jpg`, `https://images.openfoodfacts.org/images/products/…jpg` (real).
**Expected:**
- Only the last (https, host `openfoodfacts.org`/`.net` or a subdomain) is downloaded and stored as `thumbs/p<id>.jpg`; the others store no picture and make no outgoing request (check log/network).
- The browser never loads pictures from other hosts (CSP `img-src`).
**Automated:** `meal_planner/tests/test_product_data.py::test_product_pictures_only_from_open_food_facts`

### X-SEC-014 — Partner pictures always served as JPEG
**Priority:** P2   **Type:** Security
**Applies to:** both
**Preconditions:** Both linked.
**Steps:**
1. In the Essensplaner open `tracker/thumbs/p1.jpg`, `tracker/thumbs/../../etc/passwd`, `tracker/thumbs/x.html`.
2. In the tracker open `planner/thumbs/1.jpg`, `planner/thumbs/abc.jpg`.
**Expected:**
- Valid names (`^[pr]?\d{1,12}\.jpg$`) return `Content-Type: image/jpeg`, or `404 {"detail":"Bild nicht gefunden"}` if missing or not a JPEG.
- Other names: 422 (German „Ungültige Eingabe: …“) or 404; never HTML.
**Automated:** `meal_planner/tests/test_link.py::test_a_picture_from_the_other_is_passed_on_only_as_a_jpeg`, `nutrition_tracker/tests/test_planner.py::test_the_planners_pictures_come_through_the_tracker`

### X-SEC-015 — Errors don't leak internals
**Priority:** P1   **Type:** Security
**Applies to:** both
**Preconditions:** Ability to provoke an unexpected error (e.g. make `/data` read-only while saving, or send malformed but schema-valid data).
**Steps:**
1. Provoke a server error during a save.
2. Provoke a Claude network error (block outbound DNS) during an Essensplaner import.
**Expected:**
- 500 without stack trace; UI shows „Fehler im Add-on (500)“ or the error page „Das hat nicht geklappt“ with a way to reload.
- Background import error reads „Claude ist nicht erreichbar. Bitte die Internetverbindung prüfen.“; for non-API unexpected errors „Unerwarteter Fehler. Die Einzelheiten stehen im Protokoll des Add-ons.“ with the details only in the log (`unexpected error: …`).
- No English library text, file paths or SQL shown in the UI.
**Automated:** `meal_planner/tests/test_claude.py::test_errors_reach_the_user_short_and_german`, `meal_planner/tests/test_ui.py::test_an_error_shows_a_way_to_load_again`

### X-SEC-016 — Relative URLs work under the ingress prefix
**Priority:** P1   **Type:** Regression
**Applies to:** both
**Preconditions:** Browser dev tools, Network tab.
**Steps:**
1. Open each app via the sidebar; use every tab; download a backup; open a picture.
**Expected:**
- All requests go to `/api/hassio_ingress/<token>/…`; none to `/api/…`, `/thumbs/…` or `/js/…` at the HA root (no 404s).
**Automated:** partial: `meal_planner/tests/test_frontend.py::test_relative_imports_resolve`, `nutrition_tracker/tests/test_frontend.py::test_relative_imports_resolve`

### X-SEC-017 — No inline script or handlers (CSP-compatible)
**Priority:** P2   **Type:** Security
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. View source of `index.html`; search the DOM after rendering every tab for `on…=` attributes.
**Expected:**
- Only `<script type="module" src="js/app.js">`; no `onclick` etc.; behaviour via `data-act`/`data-change`/….
**Automated:** `meal_planner/tests/test_frontend.py::test_no_inline_event_handlers`, `nutrition_tracker/tests/test_frontend.py::test_no_inline_event_handlers`

### X-SEC-018 — Privacy between persons in the tracker
**Priority:** P1   **Type:** Security
**Applies to:** Ernährungstagebuch
**Preconditions:** Users Anna and Ben.
**Steps:**
1. As Anna add entries, goals, favourites.
2. As Ben open Übersicht, Tagebuch, Bericht, Favoriten; download Ben's backup.
3. As Ben call `api/entries/<Anna's entry id>` (DELETE) from the console.
**Expected:**
- Ben sees none of Anna's data; Ben's backup contains no Anna entries (products are shared and present).
- Step 3 is refused (404/403), Anna's entry remains.
- KI-Nutzung shows calls of everyone without names.
**Automated:** `nutrition_tracker/tests/test_api.py::test_profile_is_saved_per_person`, `nutrition_tracker/tests/test_api.py::test_favorites_are_per_person`, `nutrition_tracker/tests/test_api.py::test_claude_usage_is_the_add_ons_not_a_persons`

### X-SEC-019 — Spoofed user headers via the Essensplaner can't be injected
**Priority:** P2   **Type:** Security
**Applies to:** both
**Preconditions:** Both linked.
**Steps:**
1. In the Essensplaner console: `fetch('api/tracker/eaten',{method:'POST',headers:{'content-type':'application/json','x-remote-user-id':'other'},body:JSON.stringify({plan_id:<id>})})`.
**Expected:**
- HA's ingress replaces browser-sent `x-remote-user-*` headers; the entry lands in the diary of the logged-in user, not „other“.
**Automated:** partial: `meal_planner/tests/test_link.py::test_a_call_forwards_the_ha_user_and_fails_softly`

### X-SEC-020 — Outside HA (dev mode) links are off unless configured
**Priority:** P3   **Type:** Security
**Applies to:** both
**Preconditions:** Run locally with `uvicorn` (no `SUPERVISOR_TOKEN`), no `NUTRITION_TRACKER_URL`/`MEAL_PLANNER_URL`.
**Steps:**
1. `curl -i localhost:8099/api/link/recipes`; `curl -i localhost:8099/api/recipes`.
2. Set `NUTRITION_TRACKER_URL=http://localhost:8100`, restart, repeat.
**Expected:**
- 1: link → 403; other API → 200.
- 2: link → 200 for any caller (documented dev-only behaviour; never set these variables in production).
**Automated:** `meal_planner/tests/test_link.py::test_outside_home_assistant_only_the_variable_links`, `meal_planner/tests/test_link.py::test_outside_home_assistant_everyone_is_admitted_except_to_links`
