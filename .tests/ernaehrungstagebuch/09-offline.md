# Offline use (Ernährungstagebuch)

**Scope:** Working without a connection to Home Assistant (decision 0041, DOCS section „Ohne Verbindung“): the copy on the phone (`app/static/js/store.js`, `localStorage` keyed per person), the queue of changes and its replay, conflicts between devices (409, decision 0045), parked unknown barcodes, measurements offline, the status line, reload/close with unsent changes, shared phones and two tabs. Search details of the add dialog are covered elsewhere; here only what changes offline.

**Preconditions / test data:**
- Add-on in HA (for ingress, Companion app) or locally on port 8100. Chrome/Edge DevTools available: **Network → Offline** and throttling presets ("Slow 3G"), **Application → Local Storage** to inspect keys `nutrition_tracker.<person id>.queue`, `.parked`, `.entries`, `.fetched`, `.get:*`.
- Person "Anna"; second HA user "Ben" for shared-phone cases.
- Products "Haferflocken" (370 kcal/100 g) and "Vollmilch" (EAN 40084060, 64 kcal/100 g, known to Open Food Facts but not yet a product, for the barcode case). An EAN unknown to Open Food Facts, e.g. a valid made-up 8-digit EAN.
- Goal kcal 2000.
- "Go offline" = open the app online, wait until the network is idle (copy loaded), then switch DevTools to Offline (or airplane mode on the phone with the app open).
- Status texts: offline "Offline. Einträge werden auf dem Handy gespeichert." plus "(1 Änderung wartet)" / "(n Änderungen warten)"; online with a queue "1 Änderung wird übertragen …" / "n Änderungen werden übertragen …". Rejected changes: toast "Nicht gespeichert: <reason>".

---

### NT-OFF-001 — Enter food offline, sent when back online
**Priority:** P1   **Type:** Functional
**Preconditions:** Go offline.
**Steps:**
1. **Tagebuch** → **Frühstück eintragen** → search "hafer" → **Haferflocken**, amount 60 → **Eintragen**.
2. Check the diary and **Übersicht**.
3. Switch back online.
**Expected:**
- Status line: "Offline. Einträge werden auf dem Handy gespeichert. (1 Änderung wartet)".
- Entry "60 g" with a small clock ("Noch nicht übertragen"); summary "222 kcal gegessen"; week strip ring and Übersicht include the 222 kcal.
- Server has no entry until step 3; after step 3 the status line disappears, the clock goes, and `GET api/diary?day=<today>` has one entry of 60 g.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_offline_entry_is_kept_and_sent_later`

### NT-OFF-002 — Status line counts and wording
**Priority:** P3   **Type:** UX
**Preconditions:** Go offline.
**Steps:**
1. Make 1 change, then 2 more.
2. Go online with throttling "Slow 3G" and watch the line.
**Expected:**
- "(1 Änderung wartet)", then "(3 Änderungen warten)"; parked barcodes count as well.
- While sending: "3 Änderungen werden übertragen …" … "1 Änderung wird übertragen …", then the line disappears.
- The line is on top of every tab (Übersicht, Tagebuch, Rezepte, Bericht, Profil).
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_offline_entry_is_kept_and_sent_later`

### NT-OFF-003 — Change and delete offline with undo
**Priority:** P1   **Type:** Functional
**Preconditions:** An entry today, synced. Go offline.
**Steps:**
1. Tap the entry → change the amount → **Speichern**.
2. Tap it → **Löschen** → **Rückgängig** in the toast.
3. Go online.
**Expected:**
- Each step shows at once with the clock on the entry; sums update immediately.
- After 3 the server has the entry with the changed amount (not deleted); queue empty.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_offline_delete_with_undo_and_unknown_day`

### NT-OFF-004 — Move, copy and bulk delete offline
**Priority:** P2   **Type:** Functional
**Preconditions:** Three entries today, synced. Go offline.
**Steps:**
1. **Auswählen** → select two entries → **Verschieben** to yesterday, **Abend**.
2. Select the remaining one → **Kopieren** to tomorrow.
3. Go online.
**Expected:**
- Moves/copies show immediately on the target days with clocks; today's sums drop accordingly.
- After sync the server matches the screen; copies have new ids and appear once.
**Automated:** none (manual only)

### NT-OFF-005 — Copy a meal from another day offline
**Priority:** P2   **Type:** Functional
**Preconditions:** Yesterday's breakfast on the phone (opened in the last 14 days). Go offline.
**Steps:**
1. **Tagebuch** → copy icon ("Von einem anderen Tag kopieren") → pick yesterday → **Frühstück**.
2. In the same dialog pick a day 40 days ago that was never opened.
**Expected:**
- Step 1 copies the entries into today with clocks.
- Step 2 shows "Dieser Tag ist nicht auf dem Handy gespeichert." and nothing to copy.
**Automated:** none (manual only)

### NT-OFF-006 — Days that are not on the phone
**Priority:** P2   **Type:** Edge case
**Preconditions:** Online: app opened (loads the last 14 days). Entries on the server 20 and 40 days ago, never opened. Go offline.
**Steps:**
1. Pick the day 40 days ago in **Tagebuch**.
2. Online again, open the day 20 days ago, go offline, open it again.
**Expected:**
- Step 1: notice "Dieser Tag ist nicht auf dem Handy gespeichert. Was schon eingetragen ist, erscheint, sobald Home Assistant erreichbar ist."; entering is still possible.
- Step 2: the day (and its whole week) was loaded and shows offline without notice.
- After going online the 40-days-ago entries appear.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_offline_delete_with_undo_and_unknown_day`

### NT-OFF-007 — Days older than 62 days are dropped from the phone
**Priority:** P3   **Type:** Edge case
**Preconditions:** Online: open a day 70 days ago (loads its week), then today.
**Steps:**
1. Inspect `nutrition_tracker.<id>.entries` in Local Storage after the next load of any week.
2. Go offline and open the day 70 days ago.
**Expected:**
- Days before today − 62 days are removed from `entries` and `fetched`.
- Offline that day shows the "nicht auf dem Handy gespeichert" notice.
**Automated:** none (manual only)

### NT-OFF-008 — Search offline
**Priority:** P2   **Type:** Functional
**Preconditions:** Go offline.
**Steps:**
1. Open the add dialog and search "hafer", then "Tomaten", then a word no own product has.
**Expected:**
- Hint "Ohne Verbindung: nur Produkte und Rezepte, die schon auf dem Handy sind."
- Own products and recipes (and the Essensplaner's recipes if cached) are found, plurals too ("Tomaten" finds "Tomate").
- No Open Food Facts results, no Bundeslebensmittelschlüssel results, no "… allgemein schätzen" offer, no automatic Open Food Facts search.
- Favourites, **Kürzlich eingetragen** with **+** (the meal's own section and „Kürzlich eingetragen · andere Mahlzeiten“) and the Rezepte tab work from the copy; **+** under „andere Mahlzeiten“ queues the entry in the dialog's meal.
- Right after updating the add-on, before the app has been online once: the dialog shows the meal's own section and „Zuletzt gesucht“ without „andere Mahlzeiten“, and no error.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_other_meals_and_plus_work_offline_from_the_copy`, `nutrition_tracker/tests/test_ui.py::test_an_old_copy_of_the_recent_items_without_others_still_shows`

### NT-OFF-009 — Online-only actions say so
**Priority:** P2   **Type:** Negative
**Preconditions:** Go offline.
**Steps:**
1. **Profil** → change a goal → **Speichern**.
2. Tap the favourite heart of a product; create a product **Von Hand**; edit a recipe → **Speichern**; tap **Teilen** in a recipe; switch the sensors (inside Home Assistant).
**Expected:**
- Step 1: "Ohne Verbindung lässt sich das Profil nicht speichern. Die Eingaben bleiben stehen: bitte später noch einmal „Speichern“." under the form, no toast (NT-GOAL-015).
- Step 2: each shows the toast "Keine Verbindung zu Home Assistant"; the heart and the sensor switch return to their previous state, open forms keep what was typed.
- Nothing is queued: the count in the status line doesn't change.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_saving_the_profile_offline_says_it_needs_a_connection`, `nutrition_tracker/tests/test_ui.py::test_failed_requests_leave_the_heart_and_buttons_as_they_were`

### NT-OFF-010 — Unknown barcode offline is parked and entered later
**Priority:** P1   **Type:** Functional
**Preconditions:** Go offline. Vollmilch (40084060) is not a product yet.
**Steps:**
1. **Frühstück eintragen** → **Strichcode scannen** → type 40084060 → **Suchen**.
2. Dialog "Unbekanntes Produkt": Menge 250, slot Frühstück → **Merken**.
3. Go online.
**Expected:**
- Dialog text: "EAN 40084060 ist nicht auf dem Handy, und ohne Verbindung lässt es sich nicht nachschlagen. …"; toast "Gemerkt, wird mit Verbindung eingetragen".
- Diary row "Unbekanntes Produkt" with "EAN 40084060 · 250 g · <time>", "Wird ergänzt, sobald Home Assistant erreichbar ist", "? kcal"; status "(1 Änderung wartet)".
- After 3: the row is replaced by "Vollmilch" 250 g, summary "160 kcal gegessen"; the product now exists for everyone.
- If someone saved the product without kcal meanwhile, the row stays, with the product's name and "Ohne kcal: ergänzen"; tap → **Produkt bearbeiten** → add the kcal → it is entered with the parked amount and time (BUG-153).
**Automated:** `nutrition_tracker/tests/test_ui.py::test_unknown_barcode_offline_is_entered_later`, `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_whose_product_has_no_kcal_waits_for_them`

### NT-OFF-011 — Parked barcode that Open Food Facts doesn't know
**Priority:** P2   **Type:** Functional
**Preconditions:** A parked EAN unknown to Open Food Facts.
**Steps:**
1. Go online and wait for the sync.
2. Tap the row; create the product by hand (name, kcal) and save.
**Expected:**
- Row text changes to "Nicht gefunden: antippen zum Anlegen".
- Tapping opens the product form ("Unbekanntes Produkt", photos or by hand); saving enters it with the parked amount, day, time and slot; toast "<name> eingetragen".
- Tapped while offline: dialog says "Open Food Facts kennt es nicht. Mit Verbindung lässt es sich hier anlegen (Fotos oder von Hand)."
**Automated:** none (manual only)

### NT-OFF-012 — Discard a parked barcode with undo
**Priority:** P3   **Type:** Functional
**Preconditions:** A parked barcode.
**Steps:**
1. Tap the row → **Verwerfen**.
2. Tap **Rückgängig**.
**Expected:**
- Row disappears, toast "Verworfen" with **Rückgängig**; undo brings it back with the same amount and time.
- Validation in the park dialog: empty amount "Bitte eine Menge eingeben.", empty time "Bitte eine Uhrzeit angeben."
**Automated:** none (manual only)

### NT-OFF-013 — Parked barcode while Open Food Facts is rate-limited or down
**Priority:** P2   **Type:** Negative
**Preconditions:** A parked EAN that Open Food Facts knows. Make the add-on's `POST api/products/off` answer 429 (rate limit, e.g. many lookups just before), 502 (Open Food Facts unreachable: block its host on the HA host) or 500 (DevTools override).
**Steps:**
1. Go online and let the sync run, once per status.
2. Let Open Food Facts answer again and wait for the next sync (at most 15 s).
**Expected:**
- 429, 502 and 500: the row stays "Wird ergänzt, sobald Home Assistant erreichbar ist"; the app does not show "Offline".
- Step 2: the barcode is looked up again and entered.
- Only an answer that Open Food Facts doesn't know the EAN (404), unusable data, or the 5th server error in a row changes the row to "Nicht gefunden: antippen zum Anlegen".
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_waits_while_open_food_facts_is_busy_or_failing` (429 and 500), `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_open_food_facts_does_not_know_is_marked_not_found`, `nutrition_tracker/tests/test_ui.py::test_a_parked_barcode_with_unusable_data_is_marked_not_found_and_the_next_is_entered`

### NT-OFF-014 — Weight entered offline shows at once
**Priority:** P2   **Type:** Functional
**Preconditions:** Bericht opened online (copy exists); weight 86 seven days ago; profile 180 cm, start 90, target 80. Go offline.
**Steps:**
1. **Bericht** → "Heute" 85 → **Eintragen**.
2. Go online.
**Expected:**
- At once: card "85,0 kg", "noch 5,0 kg bis zum Ziel", "BMI 26,2"; chart 2 points; first row "−1,0 kg" with the clock; notice "Noch nicht übertragen: <date> 85,0 kg".
- A deleted value offline shows "<date> gelöscht" in the notice.
- After 2: clocks and notice gone; `GET api/report?kind=weight` latest = 85.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_weight_entered_offline_shows_in_the_card_chart_and_list`, `nutrition_tracker/tests/test_ui.py::test_js_measurements_waiting_to_be_sent`

### NT-OFF-015 — Bericht never opened online
**Priority:** P3   **Type:** Edge case
**Preconditions:** Fresh browser profile: open the app online on Tagebuch only, go offline.
**Steps:**
1. Open **Bericht**.
2. Online, open Bericht with **1 Monat**, go offline, switch to **3 Monate** or to **Taille**.
**Expected:**
- Pages without a copy show "Keine Verbindung" with "Home Assistant ist gerade nicht erreichbar, und diese Seite ist nicht auf dem Handy gespeichert." (the report is cached per kind and period, it is not prefetched).
**Automated:** none (manual only)

### NT-OFF-016 — Entry changed on another device meanwhile (conflict)
**Priority:** P1   **Type:** Integration
**Preconditions:** Entry 50 g today synced on phone A and device B. Phone A offline.
**Steps:**
1. Phone A: change it to 80 g.
2. Device B (online): change it to 120 g.
3. Phone A online.
**Expected:**
- Phone A: toast "Nicht gespeichert: Der Eintrag wurde inzwischen auf einem anderen Gerät geändert."; the row then shows 120 g (refetched).
- Server keeps 120 g. If B had deleted it instead: "… auf einem anderen Gerät gelöscht." and the entry stays deleted.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_offline_change_of_an_entry_changed_elsewhere_is_refused`

### NT-OFF-017 — Two devices add food offline
**Priority:** P2   **Type:** Integration
**Preconditions:** Anna on phone and tablet, both offline.
**Steps:**
1. Enter different foods on both, and the same product with the same amount on both.
2. Bring both online.
**Expected:**
- All entries arrive (ids are made on each device, nothing collides or merges); the same food twice counts twice.
- Each device shows all entries after its next load of the week.
**Automated:** none (manual only)

### NT-OFF-018 — Lost response: nothing doubles
**Priority:** P1   **Type:** Edge case
**Preconditions:** DevTools; throttle to "Slow 3G".
**Steps:**
1. Enter food; while the `PUT api/entries/<id>` is pending, switch to Offline (the answer is lost).
2. Go online again.
**Expected:**
- The change is sent again with the same id; the server has the entry once (PUTs are idempotent); the same for a measurement PUT.
**Automated:** partial: `nutrition_tracker/tests/test_api.py::test_sending_an_entry_twice_changes_nothing`

### NT-OFF-019 — Server error keeps the change, gives up after 5 tries
**Priority:** P2   **Type:** Negative
**Preconditions:** DevTools request override for `api/entries/*` answering 500.
**Steps:**
1. Enter food once with a single 500, then normal answers.
2. Repeat with the override always answering 500 and wait for at least 5 sync rounds (each 15 s).
**Expected:**
- Step 1: no "Nicht gespeichert" toast; entry keeps the clock and is sent on the next sync.
- Step 2: after the 5th failed try the change is dropped with "Nicht gespeichert: Fehler im Add-on (500)" (or the server's German detail) and the entry disappears.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_an_entry_answered_with_a_server_error_is_kept_and_sent_again`

### NT-OFF-020 — Product deleted meanwhile, and a change the server refuses
**Priority:** P2   **Type:** Negative
**Preconditions:** Phone offline. Product "Test-Müsli" on the phone's copy.
**Steps:**
1. Phone: enter 50 g Test-Müsli, then a quick entry "Kuchen" with 25000 kcal, then a quick entry "Apfel" with 50 kcal.
2. Device B (online): **Profil** → **Produkte und Nährwerte** → delete Test-Müsli.
3. Phone online.
4. Repeat with an Essensplaner recipe that is deleted in the Essensplaner before the phone is back online.
**Expected:**
- The Test-Müsli entry is kept with the name, amount and values the phone had, like an older entry of a deleted product; no "Nicht gespeichert" for it.
- "Kuchen" is refused: it disappears from the diary and the toast "Nicht gespeichert: Ungültige Eingabe: kcal" shows for 8 s; something entered at that moment shows its "… eingetragen" with "Rückgängig" after it.
- "Apfel" is still sent and stored: a refused change doesn't hold up the ones behind it.
- Step 4: the recipe's entry is kept the same way.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_an_offline_entry_of_a_product_deleted_meanwhile_is_kept`, `nutrition_tracker/tests/test_ui.py::test_an_offline_entry_of_an_essensplaner_recipe_deleted_meanwhile_is_kept`, `nutrition_tracker/tests/test_api.py::test_an_entry_of_a_product_deleted_meanwhile_is_saved_with_the_phones_values`, `nutrition_tracker/tests/test_ui.py::test_the_refusal_of_an_older_change_comes_before_the_success_of_a_new_one` (the refused kcal: manual)

### NT-OFF-021 — Reload or close with unsent changes
**Priority:** P1   **Type:** Edge case
**Preconditions:** Offline with 2 queued changes.
**Steps:**
1. Close the Companion app (or the tab) while offline.
2. Try to open the add-on while still offline.
3. Restore the connection and open the add-on.
**Expected:**
- Step 2: the add-on page doesn't load (it comes through HA ingress); DOCS: "Die App selbst lässt sich nur mit Verbindung zu Home Assistant öffnen".
- Step 3: the queue from `localStorage` is sent at start; entries appear on the server once; status line clears.
**Automated:** none (manual only)

### NT-OFF-022 — Home Assistant unreachable at start, the copy is shown
**Priority:** P2   **Type:** Edge case
**Preconditions:** App loaded once online. Then keep the page open, block `api/*` only (DevTools request blocking), and reload the page from cache if possible.
**Steps:**
1. Open Tagebuch, enter food.
**Expected:**
- The last copy is shown; changes are queued with the page tag and are not sent before `api/profile` confirms the person; then they go to that person.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_a_shared_phone_sends_no_change_as_another_person`

### NT-OFF-023 — Shared phone: Anna's changes never go out as Ben
**Priority:** P1   **Type:** Security
**Preconditions:** One phone/browser used by Anna and Ben (different HA logins).
**Steps:**
1. Anna: offline, enter weight 61,5 → close.
2. Log in to HA as Ben, open the add-on online.
3. Log in as Anna again and open the add-on.
**Expected:**
- Step 2: Ben does not see 61,5 or any of Anna's entries; nothing is stored for Ben; Anna's cached reads are removed from `localStorage`, only `nutrition_tracker.<anna>.queue` (and `.parked`) remain.
- Step 3: Anna's weight is sent and stored for Anna.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_shared_phone_sends_no_change_as_another_person`

### NT-OFF-024 — Two tabs of the app
**Priority:** P2   **Type:** Edge case
**Preconditions:** Two browser tabs with the add-on (over https for Web Locks, and once over http).
**Steps:**
1. Offline in both, enter food in each, go online.
**Expected:**
- Every change is sent exactly once (one tab sends at a time; sent changes are removed by id); no duplicates on the server.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_two_tabs_send_every_change_once`

### NT-OFF-025 — Slow connection: copy first, fresh data later
**Priority:** P2   **Type:** UX
**Preconditions:** DevTools throttling with > 1,5 s latency; data changed on another device.
**Steps:**
1. Switch between tabs and days.
2. Open an entry dialog while fresh data arrives.
**Expected:**
- A view shows the copy after 1,5 s at the latest, then re-renders with fresh data.
- With a dialog open, the redraw waits until it closes; while typing in a filter field it waits too (text and keyboard stay).
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_a_change_sent_while_a_dialog_was_open_shows_once_it_closes`, `nutrition_tracker/tests/test_ui.py::test_fresh_data_doesnt_take_the_filter_away_while_typing`

### NT-OFF-026 — Sync triggers
**Priority:** P3   **Type:** Functional
**Preconditions:** Queued changes, offline.
**Steps:**
1. Restore the network without touching the app; wait.
2. Repeat: put the Companion app in the background, restore network, bring it to the foreground.
**Expected:**
- Step 1: sent on the browser's `online` event or within 15 s.
- Step 2: sent when the app becomes visible; the view redraws.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_offline_entry_is_kept_and_sent_later`

### NT-OFF-027 — Expired HA session
**Priority:** P2   **Type:** Negative
**Preconditions:** App open for a long time until the ingress session expires (or DevTools override answering 401 for `api/*`).
**Steps:**
1. Enter food.
**Expected:**
- Treated as offline: the entry is queued with the clock; toast "Die Sitzung ist abgelaufen." with **Neu laden** (at most once a minute).
- After **Neu laden** the queue is sent.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_an_expired_session_offers_to_load_again`

### NT-OFF-028 — Essensplaner recipe entered offline, Essensplaner down at sync
**Priority:** P2   **Type:** Integration
**Preconditions:** Both add-ons; Essensplaner recipes cached. Offline: enter an Essensplaner recipe (1 Portion) and then a product. Stop the Essensplaner add-on, then bring the phone online.
**Steps:**
1. Watch the status line and the server.
**Expected:**
- The status line does not say "Offline"; it shows the changes still waiting.
- The Essensplaner entry waits (the server answers 502 „Der Essensplaner ist gerade nicht erreichbar.“) without using up its tries, and is sent once the Essensplaner is back. Changes are sent in order, so the product entry behind it waits too.
- Nothing is lost and no „Nicht gespeichert“ appears.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_an_entry_answered_with_a_service_error_of_the_add_on_waits_without_offline`

### NT-OFF-029 — Phone storage full
**Priority:** P3   **Type:** Edge case
**Preconditions:** App open. To fill the storage, run in the DevTools console: `for (let n = 1e6; n >= 1; n = Math.floor(n / 2)) try { for (;;) localStorage.setItem('fill' + Math.random(), 'x'.repeat(n)); } catch {}`
**Steps:**
1. Online: fill the storage; enter food.
2. Go offline. Fill the storage again and enter "Haferflocken"; do both once more.
3. Go online.
4. Repeat step 2, but close the app before going online; open it again online.
5. Clean up: remove the `fill…` keys.
**Expected:**
- Step 1: the entry is sent and the app works as usual (console warning "Speicher auf dem Handy voll").
- Step 2: the first entry may still show the usual toast (the app makes room for it by dropping its copies and stores it). The second says "Haferflocken eingetragen. Der Speicher auf dem Handy ist voll: Die Änderung bleibt nur erhalten, bis die App geschlossen wird." with **Rückgängig**; status line "Offline. Der Speicher auf dem Handy ist voll: Neue Änderungen bleiben nur, bis die App geschlossen wird."; both show with the clock.
- Step 3: both entries are sent, each once; the status line disappears.
- Step 4: an entry whose toast said so is lost; one with the usual toast is sent.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_with_a_full_storage_a_change_is_sent`, `nutrition_tracker/tests/test_ui.py::test_a_full_storage_makes_room_for_a_change`, `nutrition_tracker/tests/test_ui.py::test_a_change_only_the_page_has_says_so_and_is_sent_later`
