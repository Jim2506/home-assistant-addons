# Ernährungstagebuch: Persons and privacy

**Scope:** How the tracker identifies the person (`app/persons.py`, ingress headers `X-Remote-User-Id`, `X-Remote-User-Display-Name` / `X-Remote-User-Name`), the ingress-only guard (`main.py` `only_ingress`), and that diary, goals, favourites, recent/searched items, recipes (until shared), recipe pictures and the phone's offline copy stay per person. Products are shared by design.

**Preconditions / test data**
- Real HA install with the add-on, two HA users **Anna** and **Ben** (both non-admin is fine), each logged in on their own device/browser profile.
- For API-level checks outside HA: `uvicorn app.main:app --port 8100` and a REST client that can set the ingress headers; inside HA `SUPERVISOR_TOKEN` is set.
- Anna has: goals (kcal 2000), 3 diary entries today, 1 favourite product, 1 private recipe with a photo, 1 searched product.
- Ben has an empty diary and no profile.

### NT-PER-001 — Logged-in HA user is shown in the profile
**Priority:** P1   **Type:** Functional
**Preconditions:** Real HA; Anna logged in.
**Steps:**
1. Open the Ernährungstagebuch panel.
2. Go to **Profil**.
**Expected:**
- Text „Angemeldet als **Anna**. Tagebuch, Ziele und Favoriten sieht nur diese Person; die Produkte teilen sich alle.“ is shown.
- No notice „Kein Home-Assistant-Benutzer erkannt …“.
**Automated:** `nutrition_tracker/tests/test_api.py::test_person_comes_from_the_ingress_headers`

### NT-PER-002 — Diary of one person is invisible to the other
**Priority:** P1   **Type:** Security
**Preconditions:** Anna has 3 entries today; Ben has none.
**Steps:**
1. As Ben open **Tagebuch** for today.
2. As Ben open **Übersicht** and the week strip for this week.
**Expected:**
- Ben sees no entries, „0 kcal gegessen“, all slots empty; week rings are empty.
- Anna still sees her 3 entries and totals.
**Automated:** `nutrition_tracker/tests/test_api.py::test_diary_is_private`, `nutrition_tracker/tests/test_recipes.py::test_week_is_private`

### NT-PER-003 — Goals and slot times are per person
**Priority:** P1   **Type:** Security
**Preconditions:** Anna saved kcal 2000, noon from 12:00. Ben has no profile.
**Steps:**
1. As Ben open **Profil**.
2. As Ben open **Tagebuch**.
**Expected:**
- Ben's goal fields are empty, „Mittag ab“ 11:00 and „Abend ab“ 15:00 (defaults).
- Ben's diary card shows the link „Ziel festlegen“ instead of „noch … kcal“.
**Automated:** `nutrition_tracker/tests/test_api.py::test_profile_is_saved_per_person`

### NT-PER-004 — Favourites and „Zuletzt gesucht“ are per person
**Priority:** P1   **Type:** Security
**Preconditions:** Anna has 1 favourite and 1 searched product.
**Steps:**
1. As Ben open **Tagebuch** → **+** → tab **Favoriten**.
2. Switch to **Suche** with an empty search field.
**Expected:**
- Favoriten shows „Noch keine Favoriten. Beim Eintragen mit dem Herz merken.“
- No „Zuletzt gesucht“ and no „Kürzlich eingetragen“ section; „Suche ein Lebensmittel oder scanne einen Strichcode.“ is shown.
**Automated:** `nutrition_tracker/tests/test_api.py::test_favorites_are_per_person`, partial: `test_recent_per_slot_with_last_amount`

### NT-PER-005 — Products are shared between persons
**Priority:** P2   **Type:** Functional
**Preconditions:** Anna creates product „Testquark“ by hand.
**Steps:**
1. As Ben search „Testquark“ in the add dialog.
2. As Ben open **Profil** → **Produkte und Nährwerte**.
**Expected:**
- Ben finds and can enter „Testquark“; it is listed on the products page.
- Search ranking: products Ben entered most often come first, independent of Anna's usage.
**Automated:** `nutrition_tracker/tests/test_api.py::test_products_are_shared_between_persons`, `test_product_search_puts_what_the_person_eats_first`

### NT-PER-006 — Request without user headers inside HA is refused
**Priority:** P1   **Type:** Security
**Preconditions:** Real HA (or `SUPERVISOR_TOKEN` set locally); a request through the ingress address without `X-Remote-User-Id`.
**Steps:**
1. Send `GET api/diary?day=<today>` without the user headers.
**Expected:**
- HTTP 403 with detail „Ohne angemeldeten Home-Assistant-Benutzer gibt es kein Tagebuch. Bitte neu laden.“
- No row for a person „local“/„Ich“ is created.
**Automated:** `nutrition_tracker/tests/test_api.py::test_without_headers_inside_home_assistant_the_request_is_refused`

### NT-PER-007 — Outside HA everything belongs to „Ich“
**Priority:** P2   **Type:** Functional
**Preconditions:** Local uvicorn without `SUPERVISOR_TOKEN`, no headers.
**Steps:**
1. Open `http://localhost:8100/` → **Profil**.
2. Add one entry, reload in a second browser.
**Expected:**
- Notice „Kein Home-Assistant-Benutzer erkannt (Aufruf außerhalb von Home Assistant). Alles wird unter „Ich“ gespeichert.“
- Both browsers see the same entry (one shared diary).
- The **In Home Assistant** sensor block is not shown.
**Automated:** `nutrition_tracker/tests/test_api.py::test_without_headers_everything_belongs_to_one_local_person`, `nutrition_tracker/tests/test_ui.py::test_no_sensor_switch_outside_home_assistant`

### NT-PER-008 — Direct access to the add-on port bypassing ingress is refused
**Priority:** P1   **Type:** Security
**Preconditions:** Real HA; another container/host on the HA network can reach the add-on's internal address.
**Steps:**
1. From a non-ingress address call `GET /api/diary?day=<today>` with forged `X-Remote-User-Id: <Anna's id>`.
**Expected:**
- HTTP 403 „Nur über Home Assistant erreichbar.“; forged headers are never evaluated.
- `GET /api/health` from the Supervisor watchdog still answers `{"ok": true}`.
**Automated:** `nutrition_tracker/tests/test_security.py::test_inside_home_assistant_only_ingress_is_answered`, `test_the_watchdog_reaches_the_health_check`

### NT-PER-009 — Entry IDs of another person cannot be overwritten
**Priority:** P1   **Type:** Security
**Preconditions:** Anna's entry id `E` known (e.g. from her browser dev tools).
**Steps:**
1. As Ben `PUT api/entries/E` with a valid quick entry body.
2. As Ben `DELETE api/entries/E`.
3. As Ben `POST api/entries/bulk` `{action:"move", ids:[E], day:"2020-01-01"}`.
**Expected:**
- Step 1: HTTP 409 „Diese Eintrags-ID ist schon vergeben.“
- Step 2: `{"ok": true}` but Anna's entry is unchanged (filter on person).
- Step 3: `{"changed": 0, "entries": []}`; Anna's entry stays on its day.
**Automated:** partial: `nutrition_tracker/tests/test_api.py::test_diary_is_private`

### NT-PER-010 — Bulk copy cannot reuse another person's id
**Priority:** P2   **Type:** Security
**Preconditions:** Anna's entry id `E`; Ben owns entry `B`.
**Steps:**
1. As Ben `POST api/entries/bulk` `{action:"copy", ids:[B], new_ids:[E], day:<today>}`.
**Expected:**
- `changed` is 0; no copy is made; Anna's entry `E` is untouched.
**Automated:** none (manual only)

### NT-PER-011 — Private recipe and its picture stay private
**Priority:** P1   **Type:** Security
**Preconditions:** Anna's private recipe id `R` with photo (`thumbs/rR.jpg`).
**Steps:**
1. As Ben open **Rezepte**.
2. As Ben request `api/recipes/R` and `thumbs/rR.jpg`.
**Expected:**
- Ben's list does not contain the recipe.
- `api/recipes/R` → 404 „Rezept nicht gefunden“; `thumbs/rR.jpg` → 404 „Bild nicht gefunden“.
- After Anna shares it with Ben, both answer 200; after Ben entered it once and Anna unshares, the picture stays visible to Ben (he ate it) but the recipe is 404.
**Automated:** `nutrition_tracker/tests/test_recipes.py::test_recipes_are_private_by_default`, `test_a_recipe_picture_is_shown_only_to_who_sees_the_recipe_or_ate_it`

### NT-PER-012 — Renamed HA user keeps the diary
**Priority:** P2   **Type:** Edge case
**Preconditions:** Anna has entries.
**Steps:**
1. In HA rename Anna's display name to „Anna M.“.
2. Reload the tracker; open **Profil** and a shared recipe in Ben's account.
**Expected:**
- Diary unchanged (keyed by the user id, not the name); profile says „Angemeldet als Anna M.“.
- Ben sees „von Anna M.“ on Anna's shared recipe.
**Automated:** `nutrition_tracker/tests/test_api.py::test_renamed_ha_user_is_updated`

### NT-PER-013 — Unicode and long display names
**Priority:** P3   **Type:** Edge case
**Preconditions:** HA user with display name of 120 characters incl. emoji/umlauts, e.g. „Jürgen 🍕 …“.
**Steps:**
1. Open the tracker as that user, then share a recipe with them from Anna.
**Expected:**
- Name is stored cut to 100 characters, shown escaped (no markup interpretation) in **Profil** and the „Teilen“ person list.
**Automated:** none (manual only)

### NT-PER-014 — Two users with the same display name
**Priority:** P2   **Type:** Edge case
**Preconditions:** Two HA users both named „Alex“.
**Steps:**
1. Both open the tracker and enter food.
2. Anna opens **Teilen** on a recipe.
**Expected:**
- Each sees only own entries; „Bestimmte Personen“ lists „Alex“ twice (different ids); sharing with one doesn't reveal it to the other.
**Automated:** partial: `nutrition_tracker/tests/test_integrity.py::test_two_persons_with_the_same_name_get_different_keys` (sensor keys only)

### NT-PER-015 — Shared phone: offline copy and queue do not leak to the next user
**Priority:** P1   **Type:** Security
**Preconditions:** One tablet/browser; Anna logged in, app opened once (offline copy filled).
**Steps:**
1. As Anna go offline, add an entry (queued, small clock icon).
2. Log out of HA, log in as Ben on the same browser, go online, open the tracker.
**Expected:**
- Ben does not see Anna's days, favourites, recipes or her queued entry.
- Anna's queued entry is not sent as Ben; it is sent when Anna opens the app again.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_shared_phone_sends_no_change_as_another_person`

### NT-PER-016 — Backup contains only own data
**Priority:** P1   **Type:** Security
**Preconditions:** Anna and Ben each have entries and recipes.
**Steps:**
1. As Anna **Profil** → **Sichern und wiederherstellen** → **Datei sichern**.
2. Inspect the JSON.
**Expected:**
- Only Anna's entries, profile, measurements, own recipes, favourites; all products. No entries/recipes of Ben.
**Automated:** `nutrition_tracker/tests/test_backup.py::test_the_file_moves_to_another_person`
