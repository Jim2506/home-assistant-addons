# Recipe import

**Scope:** Adding recipes to the Essensplaner by import: Instagram links, recipe web pages, pasted text, photos/screenshots, links shared from the HA Companion app (`app/share.py`), the background import jobs and their announcements (`app/jobs.py`, `js/imports.js`, `views/import.js`), Instagram login options, the yt-dlp updater (`app/updater.py`), German error messages, and the per-person Claude limits (`app/claude.py` `spend()`: 10 per minute, `claude_daily_limit` per day). Manual entry is in 02-recipes.md.

**Preconditions / test data:**
- Essensplaner 0.42.3 installed in HA (ingress), opened in the Companion app on a phone (390 px wide) unless a case says otherwise; a second phone or browser logged in as another HA user for multi-device cases.
- `anthropic_api_key` set to a valid key (real Anthropic calls cost money: roughly 1–3 US cents per import with `claude-sonnet-5-5`).
- Test links: one public Instagram reel with the recipe in the caption, one Instagram post whose recipe is only in the comments ("Kommentiere REZEPT"), one German recipe page with schema.org data (e.g. a Chefkoch recipe), one English recipe blog, one page without structured data, one page that only renders via JavaScript, one link that redirects to another page, one URL returning 404.
- A cookbook page photo and two screenshots of a recipe (JPEG/PNG), plus a 5th image to exceed the limit.
- Collections: "Unsortiert" plus at least "Abends".
- Add-on log open (Settings → Add-ons → Essensplaner → Protokoll) to check technical details.

---

### MP-IMP-001 — Import a recipe web page in the background
**Priority:** P1   **Type:** Functional
**Preconditions:** API key set. Collections tab open, inside collection "Abends".
**Steps:**
1. Tap the round „Rezept hinzufügen“ (+) button.
2. Paste the schema.org recipe page link into „Link (Instagram oder Rezeptseite)“; leave „Sammlung“ at the preselected value.
3. Tap „Importieren“.
4. Keep using the app (e.g. open another collection) until the import ends.
**Expected:**
- The „Sammlung“ dropdown is preselected with „Abends“ (the open collection).
- The dialog closes immediately; the collections page shows the notice „Ein Rezept wird importiert … Du kannst solange weitermachen.“
- When done, a snackbar „„<Titel>“ importiert.“ with „Ansehen“ appears (about 6 s); „Ansehen“ opens the recipe.
- The recipe is in „Abends“, has German title/ingredients/steps, a picture (stored as `thumbs/<id>.jpg`), times and nutrition from the page where it states them, and the „Original“ chip links to the page.
- The banner disappears after the job ends.
**Automated:** `meal_planner/tests/test_ui.py::test_import_runs_in_the_background`; `meal_planner/tests/test_api.py::test_background_import_job`; `meal_planner/tests/test_importer.py::test_web_page_with_schema_org`

### MP-IMP-002 — Import an Instagram reel
**Priority:** P1   **Type:** Integration
**Preconditions:** Real HA install, real API key, public reel with the full recipe in its caption. No Instagram login configured.
**Steps:**
1. „Rezept hinzufügen“ → paste the reel link (`https://www.instagram.com/reel/…/`) → „Importieren“.
2. Wait for the snackbar; open the recipe.
**Expected:**
- Recipe saved with German title, ingredients (names unified with existing ones, e.g. „Knoblauch“ not „Knoblauchzehen“; variants like „light“ in the hint, preparation like „gewürfelt“ only in the recipe), steps and the reel's picture.
- Add-on log shows no error; the import usually ends within a minute.
**Automated:** partial: `meal_planner/tests/test_importer.py::test_instagram_url_uses_caption_fetch`, `meal_planner/tests/test_importer.py::test_ytdlp_reads_a_reel` (stubbed; no real Instagram)

### MP-IMP-003 — English recipe page comes back in German
**Priority:** P2   **Type:** Functional
**Preconditions:** Real API key, an English recipe blog link.
**Steps:**
1. Import the English link.
2. Open the recipe.
**Expected:**
- Title, ingredient names, units (from the fixed unit list: g, kg, ml, l, EL, TL, Stk., Prise, Bund, Dose, Packung) and steps are German; cups/ounces are converted or kept as amounts without a foreign unit.
**Automated:** partial: `meal_planner/tests/test_importer.py::test_live_english_caption_comes_back_german` (opt-in `-m live`)

### MP-IMP-004 — Page without structured data and JavaScript-only page
**Priority:** P2   **Type:** Edge case
**Preconditions:** A blog page without schema.org recipe data; a page that renders only with JavaScript.
**Steps:**
1. Import the page without structured data.
2. Import the JavaScript-only page.
**Expected:**
- Step 1: the recipe is extracted from the visible page text (at most 20 000 characters are sent to the model) and saved.
- Step 2: the snackbar says „Import fehlgeschlagen: Seite enthält kaum Text (evtl. nur per JavaScript geladen)“ with „Nochmal“.
**Automated:** `meal_planner/tests/test_importer.py::test_web_page_without_schema_uses_visible_text`; `meal_planner/tests/test_importer.py::test_web_page_without_text_fails`; `meal_planner/tests/test_importer.py::test_page_text_is_truncated`

### MP-IMP-005 — Pasted text after a failed link („Nochmal“)
**Priority:** P1   **Type:** Functional
**Preconditions:** A link that fails (e.g. Instagram blocked, or a 404 URL).
**Steps:**
1. Import the failing link; wait for „Import fehlgeschlagen: …“.
2. Tap „Nochmal“ in the snackbar (within 12 s).
3. Paste the recipe text into „Optional: Beschreibungstext einfügen, falls der Link nicht klappt“ and tap „Importieren“.
**Expected:**
- „Nochmal“ reopens „Rezept hinzufügen“ with the link prefilled and the cursor in the text field.
- The recipe is extracted from the pasted text (the text wins over the link); the link is stored as „Original“ source, and its picture is used if one can be read from the page.
**Automated:** `meal_planner/tests/test_ui.py::test_failed_import_offers_the_dialog_again`; `meal_planner/tests/test_importer.py::test_pasted_text_wins_over_link`

### MP-IMP-006 — Pasted text only, without a link
**Priority:** P2   **Type:** Functional
**Preconditions:** A recipe copied from a messenger, no link.
**Steps:**
1. „Rezept hinzufügen“ → paste only the text → „Importieren“.
**Expected:**
- Recipe saved without „Original“ chip and with the letter placeholder instead of a picture.
- If the text names no servings, the recipe gets 2 servings and the chip „Portionen geschätzt“ (see MP-REC-006).
**Automated:** `meal_planner/tests/test_api.py::test_import_stores_recipe_with_default_servings`; `meal_planner/tests/test_api.py::test_guessed_servings_flag`

### MP-IMP-007 — Import from photos / screenshots
**Priority:** P1   **Type:** Functional
**Preconditions:** Real API key; a cookbook photo split over two pictures.
**Steps:**
1. „Rezept hinzufügen“ → „Foto oder Screenshot“ → choose both pictures.
2. Check the text next to the button.
3. „Importieren“.
4. Repeat with the camera (take one photo).
**Expected:**
- The label changes from „z. B. eine Kochbuchseite“ to „2 Bilder ausgewählt“ („1 Bild ausgewählt“ for one).
- Pictures are scaled down to at most 2000 px before upload; the upload may take up to 60 s.
- The recipe is read from the pictures and saved (no picture of the recipe is kept as thumbnail).
**Automated:** `meal_planner/tests/test_ui.py::test_import_from_a_photo`; `meal_planner/tests/test_api.py::test_import_from_images`; `meal_planner/tests/test_importer.py::test_import_from_images`

### MP-IMP-008 — More than four pictures, wrong file type
**Priority:** P2   **Type:** Negative
**Preconditions:** Five images; one non-image file renamed to `.jpg` (via API).
**Steps:**
1. In the dialog choose five pictures at once.
2. Via API: `POST api/imports` with 5 entries in `images`.
3. Via API: `POST api/imports` with one base64 string that is not an image.
**Expected:**
- Step 1: the label says „Höchstens 4 Bilder auf einmal.“ and no picture is kept.
- Step 2: 422 „Ungültige Eingabe: Bilder“.
- Step 3: the job fails with „Das Bild ist kein JPEG, PNG, GIF oder WebP.“
**Automated:** partial: `meal_planner/tests/test_claude.py::test_other_pictures_are_refused_in_german` (picture type only)

### MP-IMP-009 — Nothing entered / no collection name
**Priority:** P2   **Type:** Negative
**Preconditions:** Import dialog open.
**Steps:**
1. Tap „Importieren“ with all fields empty.
2. Pick „+ Neue Sammlung …“ in „Sammlung“, leave „Name der neuen Sammlung“ empty, enter a link, „Importieren“.
3. Via API: `POST api/imports` with `{}`.
**Expected:**
- Step 1: red text „Bitte einen Link, Text oder ein Foto angeben.“; dialog stays open.
- Step 2: „Bitte einen Namen für die neue Sammlung eingeben.“
- Step 3: 400 „Link, Beschreibungstext oder Foto nötig“.
**Automated:** `meal_planner/tests/test_api.py::test_import_needs_link_or_text`; `meal_planner/tests/test_api.py::test_import_needs_url_or_caption`

### MP-IMP-010 — Import into a new collection (case-insensitive names)
**Priority:** P2   **Type:** Functional
**Preconditions:** Collection „Abends“ exists.
**Steps:**
1. Import with „+ Neue Sammlung …“ and name „Meal Prep“.
2. Import another link with „+ Neue Sammlung …“ and name „abends“.
**Expected:**
- Step 1: collection „Meal Prep“ is created and holds the recipe.
- Step 2: no second collection; the recipe lands in „Abends“ (existing spelling).
**Automated:** `meal_planner/tests/test_api.py::test_import_registers_collection`; `meal_planner/tests/test_integrity.py::test_a_collection_is_made_once`

### MP-IMP-011 — Link without `https://` or with another scheme
**Priority:** P3   **Type:** Negative
**Preconditions:** Import dialog open.
**Steps:**
1. Enter `www.chefkoch.de/rezepte/…` (no `https://`) → „Importieren“.
2. Enter `javascript:alert(1)` → „Importieren“.
**Expected:**
- Step 1: the link is completed to `https://www.chefkoch.de/rezepte/…` and imported; „Original“ in the recipe opens it.
- Step 2: the dialog shows „Fehlgeschlagen: Ungültige Eingabe: Link“; nothing is imported and no job appears.
**Automated:** `meal_planner/tests/test_api.py::test_an_import_link_without_scheme_gets_https`; `meal_planner/tests/test_api.py::test_an_import_link_must_be_http`

### MP-IMP-012 — Link that is already saved
**Priority:** P1   **Type:** Functional
**Preconditions:** A recipe imported from `https://www.instagram.com/reel/ABC/`.
**Steps:**
1. Import `https://instagram.com/p/ABC` (same post, other form).
2. In the question tap „Abbrechen“.
3. Repeat and tap „Importieren“.
**Expected:**
- A question appears: „Dieser Link ist schon als „<Titel>“ gespeichert. Trotzdem noch einmal importieren?“ with „Abbrechen“ / „Importieren“ (links compare without www, scheme, query, trailing slash; Instagram /reel/, /reels/, /tv/ and /p/ are the same).
- „Abbrechen“: nothing imported, the import dialog stays open.
- „Importieren“: imported a second time (`force`), and the snackbar may add „Ähnlich wie „…“, vielleicht doppelt.“
**Automated:** `meal_planner/tests/test_ui.py::test_import_of_a_saved_link_asks_first`; `meal_planner/tests/test_api.py::test_duplicate_link_is_reported`; `meal_planner/tests/test_importer.py::test_normalize_url`

### MP-IMP-013 — Warnings: few ingredients, redirect, similar recipe, nameless ingredients
**Priority:** P2   **Type:** Edge case
**Preconditions:** A teaser text with only two ingredients; a link that redirects to another page; a recipe already saved under the same title.
**Steps:**
1. Import the teaser text.
2. Import the redirecting link.
3. Import a recipe with the same title as a saved one from another source.
**Expected:**
- The recipe is saved each time; the snackbar shows for 12 s and adds the warning:
  - „Nur 2 Zutaten erkannt, bitte prüfen.“
  - „Der Link wurde weitergeleitet zu <Ziel>, bitte prüfen, ob es das gewünschte Rezept ist.“ (the target is stored as source)
  - „Ähnlich wie „<Titel>“, vielleicht doppelt.“
- If the model returns ingredients without names: „N Zutat(en) ohne Namen ausgelassen, bitte prüfen.“
**Automated:** `meal_planner/tests/test_api.py::test_import_returns_warnings_and_keeps_the_redirect_target`; `meal_planner/tests/test_importer.py::test_few_ingredients_are_kept_with_a_warning`; `meal_planner/tests/test_cleanup.py::test_an_import_that_looks_like_a_saved_recipe_gets_a_warning`

### MP-IMP-014 — No recipe in the source
**Priority:** P2   **Type:** Negative
**Preconditions:** Instagram post with "Kommentiere REZEPT" only; a pasted text without a recipe (e.g. a news paragraph).
**Steps:**
1. Import the Instagram post.
2. Paste the non-recipe text and import.
**Expected:**
- Step 1: „Import fehlgeschlagen: Der Beitrag hat keinen Beschreibungstext mit Rezept. Bitte den Text einfügen oder ein Foto des Rezepts nehmen.“ (if every fetch method returned a caption under 40 characters) or „kein Rezept im Text: <Grund>“.
- Step 2: „Import fehlgeschlagen: kein Rezept im Text: <Grund des Modells>“; no recipe saved.
**Automated:** `meal_planner/tests/test_importer.py::test_a_post_without_caption_is_named`; `meal_planner/tests/test_importer.py::test_rejects_unusable_results`

### MP-IMP-015 — Web page errors are short and German
**Priority:** P2   **Type:** Negative
**Preconditions:** URLs: a 404 page, an unknown host, a very slow server, a page larger than 5 MB, a redirect loop.
**Steps:**
1. Import each URL.
**Expected:**
- 404: „Seite nicht abrufbar: Der Server antwortet mit Fehler 404.“
- Unknown host: „Seite nicht abrufbar: Der Server ist nicht erreichbar.“
- Slow (> 60 s overall): „Die Seite lädt zu langsam.“; timeout per read: „Seite nicht abrufbar: Der Server antwortet nicht rechtzeitig.“
- Over 5 MB: „Die Seite ist zu groß.“; more than 5 redirects: „Zu viele Weiterleitungen“.
- No English library text in the UI; details in the add-on log.
**Automated:** `meal_planner/tests/test_security.py::test_page_errors_are_short_and_german`; `meal_planner/tests/test_security.py::test_a_server_error_names_its_status`; `meal_planner/tests/test_security.py::test_endless_redirects_and_huge_pages_are_refused`; `meal_planner/tests/test_security.py::test_a_slow_page_is_given_up_after_a_minute`

### MP-IMP-016 — Links into the own network are not fetched (SSRF)
**Priority:** P1   **Type:** Security
**Preconditions:** Real HA install.
**Steps:**
1. Import `http://homeassistant.local:8123/`, `http://192.168.1.1/`, `http://127.0.0.1:8099/api/recipes`, `http://supervisor/`.
2. Import a public URL that redirects to `http://192.168.1.1/`.
**Expected:**
- Each fails with „Import fehlgeschlagen: Der Link zeigt auf eine Adresse im eigenen Netz, die wird nicht abgerufen.“ (or „Seite nicht abrufbar: Der Server ist nicht erreichbar.“ for names that don't resolve publicly).
- No request reaches the internal address (check router/HA logs); the redirect target is checked too.
**Automated:** `meal_planner/tests/test_security.py::test_links_into_the_own_network_are_not_fetched`; `meal_planner/tests/test_security.py::test_every_redirect_is_checked`; `meal_planner/tests/test_security.py::test_the_checked_address_is_the_one_connected_to`

### MP-IMP-017 — Recipe picture must be a real image
**Priority:** P2   **Type:** Security
**Preconditions:** A page whose `og:image` points to an HTML page or a file > 5 MB.
**Steps:**
1. Import the page.
**Expected:**
- The recipe is saved without picture (placeholder letter); no non-image file is written to `thumbs/`.
**Automated:** `meal_planner/tests/test_security.py::test_an_imported_recipe_keeps_only_a_real_picture`; `meal_planner/tests/test_security.py::test_thumbnails_must_be_pictures`

### MP-IMP-018 — Several imports at once, on two phones
**Priority:** P2   **Type:** Edge case
**Preconditions:** Phone A and phone B open on „Sammlungen“.
**Steps:**
1. On phone A start three imports in a row.
2. Watch phone B's collections page.
3. Wait until all end.
**Expected:**
- Phone A shows „3 Rezepte werden importiert … Du kannst solange weitermachen.“, counting down as they finish; each finished import gets its own snackbar on phone A only.
- Phone B shows the running count in its banner (polled about every 3 s while imports run) but no „importiert“ snackbar; the new recipes appear after its next render.
**Automated:** partial: `meal_planner/tests/test_api.py::test_background_import_job`

### MP-IMP-019 — Import announced after a reload and after closing the app
**Priority:** P3   **Type:** Edge case
**Preconditions:** A slow import running (e.g. photos).
**Steps:**
1. Start the import, then reload the page (pull to refresh / HA reload).
2. Start another import, then fully close the Companion app and reopen the Essensplaner after it finished.
**Expected:**
- Step 1: after the reload the snackbar „„…“ importiert.“ still appears (job ids are kept in `localStorage`, decision 0090).
- Step 2: the recipe is saved and, on reopening, the snackbar „„…“ importiert.“ appears once (BUG-008); the job is then dismissed from `GET api/imports`.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_an_import_that_ends_while_the_app_is_closed_is_announced_on_return`

### MP-IMP-020 — Add-on restarted during an import
**Priority:** P2   **Type:** Edge case
**Preconditions:** Real HA install.
**Steps:**
1. Start an import; while the banner shows, restart the add-on.
2. Reopen the Essensplaner.
**Expected:**
- The job is marked failed with „Abgebrochen: Das Add-on wurde während des Imports neu gestartet. Bitte noch einmal importieren.“; this phone shows it as „Import fehlgeschlagen: …“ with „Nochmal“ (if the session survived).
- Finished jobs from before the restart are kept.
**Automated:** `meal_planner/tests/test_api.py::test_jobs_survive_a_restart`

### MP-IMP-021 — Only the last 20 finished jobs are kept
**Priority:** P3   **Type:** Edge case
**Preconditions:** Use the API.
**Steps:**
1. Create 25 finished import jobs (e.g. failing imports of an invalid page, not polled by an open page).
2. `GET api/imports`.
**Expected:**
- At most 20 finished jobs plus the running ones are listed; the oldest are dropped.
- `DELETE api/imports/<id>` of a running job does nothing.
**Automated:** `meal_planner/tests/test_api.py::test_only_the_last_finished_jobs_are_kept`

### MP-IMP-022 — Share a link from the Companion app
**Priority:** P1   **Type:** Integration
**Preconditions:** Real HA install with the Companion app; add-on running (`homeassistant_api` access). Android and iOS if available.
**Steps:**
1. In Instagram (or a browser) tap Teilen → „Home Assistant“ (iPhone: confirm with „Senden“).
2. Open the Essensplaner while it runs.
3. Wait for the HA notification (bell in the sidebar).
**Expected:**
- The Essensplaner's collections show „Ein Rezept wird importiert …“ while it runs.
- A persistent notification titled „Essensplaner“: „Rezept „<Titel>“ importiert.“
- The recipe is in „Unsortiert“.
- A link inside shared text (e.g. "Look at this https://…!") works; trailing punctuation `.,;:!?)]` is stripped.
**Automated:** `meal_planner/tests/test_share.py::test_shared_link_is_imported_and_notified`; `meal_planner/tests/test_share.py::test_shared_url`; `meal_planner/tests/test_share.py::test_shared_link_is_stored_in_default_collection`; `meal_planner/tests/test_api.py::test_shared_links_run_as_jobs`

### MP-IMP-023 — Shared link fails, is already saved, or has no link
**Priority:** P2   **Type:** Negative
**Preconditions:** As MP-IMP-022.
**Steps:**
1. Share a link that fails (404 page).
2. Share a link that is already saved.
3. Share plain text without a link (e.g. a note).
**Expected:**
- Step 1: notification „Import fehlgeschlagen: <Grund>“ followed by the link and „Im Essensplaner kannst du stattdessen den Beschreibungstext einfügen.“
- Step 2: notification „Rezept „<Titel>“ ist schon gespeichert.“; no new recipe, no Claude action used.
- Step 3: nothing happens (no notification, no job).
**Automated:** `meal_planner/tests/test_share.py::test_failed_import_is_notified_with_the_error`; `meal_planner/tests/test_share.py::test_a_link_saved_already_is_notified_as_such`; `meal_planner/tests/test_share.py::test_shares_without_link_and_other_events_are_ignored`; `meal_planner/tests/test_api.py::test_a_shared_link_that_is_saved_already_is_not_imported_again`

### MP-IMP-024 — Share while HA restarts
**Priority:** P3   **Type:** Edge case
**Preconditions:** Real HA install.
**Steps:**
1. Share a link, then restart Home Assistant Core while the import runs.
2. Wait until HA is back.
**Expected:**
- The listener reconnects (retries every 30 s); the notification for the finished import is delivered after the reconnect (it is kept until a connection exists).
**Automated:** `meal_planner/tests/test_share.py::test_a_notification_outlasts_a_reconnect`; `meal_planner/tests/test_share.py::test_run_reconnects_after_errors`

### MP-IMP-025 — Instagram asks for a login (no login configured)
**Priority:** P2   **Type:** Negative
**Preconditions:** Real Instagram; no `instagram_sessionid` / `instagram_cookies`; Instagram blocks anonymous fetches (try several imports or a known login-walled post).
**Steps:**
1. Import the Instagram link.
**Expected:**
- „Import fehlgeschlagen: Instagram verlangt einen Login. In der Add-on-Konfiguration eine Instagram-Session-ID eintragen (siehe Dokumentation) oder den Beschreibungstext einfügen.“
- Other failures without a login word: „Der Instagram-Beitrag konnte nicht abgerufen werden. Bitte später noch einmal versuchen oder den Beschreibungstext einfügen.“
- yt-dlp/instaloader English messages only in the log.
**Automated:** `meal_planner/tests/test_importer.py::test_login_wall_without_login_suggests_session_id`; `meal_planner/tests/test_importer.py::test_other_failure_without_login_is_short`

### MP-IMP-026 — Instagram session ID option
**Priority:** P2   **Type:** Integration
**Preconditions:** Real HA install; a valid `sessionid` cookie of a secondary Instagram account.
**Steps:**
1. Enter the value in „Instagram-Session-ID“ (also try with the prefix `sessionid=` and surrounding quotes), save, restart.
2. Check the add-on log at startup.
3. Import a login-walled post.
4. Set an invalid value containing a space or `;`, restart, import a post that needs a login.
5. Clear the option, restart.
**Expected:**
- Step 2: log line „Instagram login: session ID“.
- Step 3: import works.
- Step 4: log warns „Instagram login not usable: Instagram-Session-ID ungültig“; the failing import says „Instagram-Session-ID ungültig. Abruf ohne Login fehlgeschlagen.“
- Step 5: the generated cookie file is removed; log says „Instagram login: none …“.
**Automated:** `meal_planner/tests/test_api.py::test_session_id_becomes_cookie_file_and_wins`; `meal_planner/tests/test_api.py::test_invalid_session_id_is_named`; `meal_planner/tests/test_api.py::test_cleared_session_id_removes_cookie_file`; `meal_planner/tests/test_api.py::test_startup_logs_the_instagram_login`

### MP-IMP-027 — Instagram cookies file option and expired login
**Priority:** P3   **Type:** Integration
**Preconditions:** Real HA install; a Netscape `cookies.txt`.
**Steps:**
1. Put `instagram_cookies.txt` into `/addon_configs/…_meal_planner/` with `instagram_cookies` empty; restart; import.
2. Set `instagram_cookies` to `/share/nicht_da.txt`; restart; import a login-walled post.
3. Use a cookie file of a session that was logged out in the browser; import a login-walled post.
4. Set both session ID and cookie file.
**Expected:**
- Step 1: file in the add-on config folder is used (log names it).
- Step 2: „Cookie-Datei /share/nicht_da.txt nicht gefunden. Abruf ohne Login fehlgeschlagen.“
- Step 3: „Instagram-Login abgelaufen: Session-ID bzw. Cookies in der Add-on-Konfiguration erneuern (siehe Dokumentation) oder den Beschreibungstext einfügen.“
- Step 4: the session ID wins.
**Automated:** `meal_planner/tests/test_api.py::test_a_cookie_file_in_the_add_on_config_folder_is_used`; `meal_planner/tests/test_api.py::test_import_names_missing_cookie_file`; `meal_planner/tests/test_importer.py::test_expired_login_is_named`

### MP-IMP-028 — yt-dlp stays current
**Priority:** P3   **Type:** Integration
**Preconditions:** Real HA install with internet; `update_ytdlp` on (default).
**Steps:**
1. Restart the add-on; wait about 30 s; read the log.
2. Turn `update_ytdlp` off; restart; read the log after a minute.
3. Turn it on and block internet access of the host; restart.
**Expected:**
- Step 1: „yt-dlp updated: <alt> -> <neu>“ or „yt-dlp is up to date (<version>)“; only releases at least 3 days old are taken.
- Step 2: no updater line.
- Step 3: „yt-dlp update failed: …“ warning; the add-on keeps running and imports with the image's version.
**Automated:** `meal_planner/tests/test_updater.py::test_update_reports_versions_before_and_after`; `meal_planner/tests/test_updater.py::test_loop_logs_and_survives_failures`; `meal_planner/tests/test_updater.py::test_the_image_waits_as_long_as_the_runtime_update`

### MP-IMP-029 — yt-dlp does not see the add-on's secrets
**Priority:** P1   **Type:** Security
**Preconditions:** Code review or a test build.
**Steps:**
1. Check that `via_ytdlp` and the updater's `pip` run with `importer.tool_env()` only.
2. Optionally replace `yt-dlp` with a script that dumps its environment and import an Instagram link.
**Expected:**
- The environment contains no `SUPERVISOR_TOKEN` and no `ANTHROPIC_API_KEY`; only PATH, HOME, locale, TZ, TMP, cert and proxy variables.
**Automated:** `meal_planner/tests/test_importer.py::test_ytdlp_runs_without_the_add_ons_secrets`

### MP-IMP-030 — Daily Claude limit per person
**Priority:** P1   **Type:** Functional
**Preconditions:** `claude_daily_limit` set to 2, add-on restarted. HA user A and user B.
**Steps:**
1. As user A import two recipes.
2. As user A start a third import.
3. As user B import one recipe.
4. Set `claude_daily_limit` to 0, restart, import again as user A.
**Expected:**
- Step 2: the dialog shows „Fehlgeschlagen: Für heute sind die 2 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“; no job started.
- Step 3: works (limit is per HA user, from the ingress header).
- Step 4: no limit.
- The count resets the next day (only today's row is kept).
**Automated:** `meal_planner/tests/test_api.py::test_claude_actions_are_capped_per_person`; `meal_planner/tests/test_claude.py::test_no_daily_cap_with_zero`; `meal_planner/tests/test_claude.py::test_only_today_is_kept`

### MP-IMP-031 — Per-minute limit and shared links as one person
**Priority:** P2   **Type:** Edge case
**Preconditions:** Daily limit high or 0.
**Steps:**
1. As one user start 11 imports (or facts/tidy actions) within one minute.
2. Wait a minute and try again.
3. Reach the daily limit for shared links (share links from two different phones).
**Expected:**
- The 11th action is refused: „Zu viele Anfragen an Claude in kurzer Zeit. Bitte eine Minute warten.“ (HTTP 429).
- After a minute it works again.
- Shared links count together as person "share": once its limit is used up, shares fail with the daily-limit message in the HA notification, while in-app imports of the users still work.
**Automated:** `meal_planner/tests/test_api.py::test_claude_actions_per_minute`; `meal_planner/tests/test_api.py::test_shared_links_count_as_their_own_person`

### MP-IMP-032 — Refused requests don't use a Claude action
**Priority:** P3   **Type:** Regression
**Preconditions:** `claude_daily_limit` = 1; no request to Claude yet today; a link already saved.
**Steps:**
1. Import the saved link and answer „Abbrechen“ to „Trotzdem noch einmal importieren?“.
2. Send an empty import via API (`POST api/imports` with `{}`).
3. Import a new link.
4. Import another new link.
**Expected:**
- Steps 1 and 2 (409 and 400) don't count, so step 3 still works.
- Step 4 is refused: „Für heute sind die 1 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“
**Automated:** `meal_planner/tests/test_api.py::test_refused_claude_requests_dont_count`, `meal_planner/tests/test_api.py::test_claude_actions_are_capped_per_person`; partial: `meal_planner/tests/test_ui.py::test_import_of_a_saved_link_asks_first` (step 1)

### MP-IMP-033 — Anthropic errors shown in German
**Priority:** P2   **Type:** Negative
**Preconditions:** Real HA install.
**Steps:**
1. Set an invalid `anthropic_api_key`; restart; import a link.
2. Set `model` to a non-existing model name; restart; import.
3. Remove the API key; restart; import.
**Expected:**
- Step 1: „Import fehlgeschlagen: Der Anthropic-API-Key wird nicht angenommen. Bitte in der Add-on-Konfiguration prüfen.“
- Step 2: the add-on falls back to its default model (KI-Nutzung shows that) and the import works.
- Step 3: the import fails with a short German message; no English SDK text; details in the log. Planner and shopping list keep working.
**Automated:** `meal_planner/tests/test_claude.py::test_api_errors_reach_the_ui_in_german`; `meal_planner/tests/test_claude.py::test_a_model_the_api_doesnt_know_is_replaced_by_the_default`; `meal_planner/tests/test_api.py::test_a_technical_import_error_is_shown_short_and_logged`

### MP-IMP-034 — Import offline / connection lost
**Priority:** P2   **Type:** Negative
**Preconditions:** Phone with airplane mode available.
**Steps:**
1. Open the import dialog, switch on airplane mode, tap „Importieren“.
2. Start an import online, switch to airplane mode until it would have finished, then back online.
**Expected:**
- Step 1: the generic offline handling („Keine Verbindung zu Home Assistant“), no partial job; the „Importieren“ button is enabled again.
- Step 2: polling resumes when online and the snackbar appears.
**Automated:** none (manual only)

### MP-IMP-035 — Odd model answers don't break the data
**Priority:** P2   **Type:** Security
**Preconditions:** API test with a stubbed `extract_recipe` returning odd fields (unit "Tasse", category "Foo", servings 0 or "vier", amount "1 1/2", title of 500 chars).
**Steps:**
1. Run the import with the stub.
**Expected:**
- Unknown unit → none; unknown category → „Sonstiges“; servings outside 1–100 → 2 with „Portionen geschätzt“; "1 1/2" → 1.5; title cut to 200 characters; notes/prep cut to 200; steps to 5000 characters.
- The shopping list keeps working with the recipe.
**Automated:** `meal_planner/tests/test_security.py::test_odd_model_answers_are_cleaned`; `meal_planner/tests/test_security.py::test_an_odd_answer_does_not_break_the_shopping_list`
