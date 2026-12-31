# Installation and configuration

**Scope:** Adding the add-on repository to Home Assistant, installing both add-ons from the prebuilt images, the options in `config.yaml` with their schema and translations, start-up, the health check and the panel. Feature behaviour behind each option (import, to-do sync, sensors) is covered by the per-app test plans; here only that the option is accepted, applied and shown correctly.

**Preconditions / test data**
- A test Home Assistant OS or Supervised install (amd64 or aarch64), administrator account plus one non-admin user.
- Network access to GitHub and GHCR.
- An Anthropic API key (valid) and a deliberately invalid one (e.g. `sk-ant-invalid`).
- Access to the add-on log (Settings → Add-ons → <add-on> → Protokoll) and, for some cases, a shell in the SSH add-on or `docker` on the host.
- Sources: `repository.yaml`, `meal_planner/config.yaml`, `nutrition_tracker/config.yaml`, `*/translations/de.yaml|en.yaml`, `*/app/config.py`, `shared/app/claude.py`, `*/Dockerfile`, `*/apparmor.txt`.

---

### X-INST-001 — Add the repository and see both add-ons in the store
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** Repository not yet added.
**Steps:**
1. Settings → Add-ons → Add-on Store → ⋮ → Repositories, add `https://github.com/Jim2506/home-assistant-addons`.
2. Reload the store.
**Expected:**
- A repository section „Jonas Add-ons“ appears (name from `repository.yaml`).
- It lists „Essensplaner“ (description „Rezepte aus Instagram importieren, Wochenplaner und Einkaufsliste“) and „Ernährungstagebuch“ (description „Ernährungstagebuch mit Kalorien, Makros und Produkt-Scanner, privat pro Person“), each with its icon and logo.
- The store pages show versions 0.42.3 and 0.15.3.
**Automated:** partial: `meal_planner/tests/test_addon.py::test_one_repository_address_everywhere`, `meal_planner/tests/test_addon.py::test_fits_home_assistant`

### X-INST-002 — Install uses the prebuilt image for the host architecture
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** X-INST-001 done; host is amd64 or aarch64.
**Steps:**
1. Install the Essensplaner, then the Ernährungstagebuch.
2. On the host run `docker images | grep addon-` (or check the Supervisor log).
**Expected:**
- Installation downloads `ghcr.io/jim2506/<arch>-addon-meal_planner:0.42.3` and `ghcr.io/jim2506/<arch>-addon-nutrition_tracker:0.15.3` (no local build; the Supervisor log shows a pull, not a Docker build).
- Install finishes without error on both architectures.
**Automated:** partial: `meal_planner/tests/test_published_image.py::test_ha_downloads_the_image_the_workflow_publishes`, `nutrition_tracker/tests/test_published_image.py::test_ha_downloads_the_image_the_workflow_publishes`

### X-INST-003 — Unsupported architecture is not offered
**Priority:** P3   **Type:** Negative
**Applies to:** both
**Preconditions:** A 32-bit host (armv7/armhf, e.g. Raspberry Pi OS 32-bit) or i386.
**Steps:**
1. Add the repository and open the store.
**Expected:**
- Both add-ons are marked as not available for this system / cannot be installed (`arch: [amd64, aarch64]` only).
**Automated:** none (manual only)

### X-INST-004 — First start without any options changed
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** Freshly installed, options untouched.
**Steps:**
1. Start each add-on; open the log.
2. Open the panel from the sidebar.
**Expected:**
- Both start; the Essensplaner log has `Instagram login: none (imports work without one until Instagram asks for a login)`.
- Defaults in the Konfiguration tab: `model` empty, `model_simple` = `claude-haiku-5-5`, `claude_daily_limit` = 50, `log_level` = info; Essensplaner additionally `update_ytdlp` on, `plan_sensors` on, `todo_entity` empty.
- Sidebar entries „Essensplaner“ (icon mdi:food) and „Ernährung“ (icon mdi:nutrition) appear; the apps load (Essensplaner starts on „Sammlungen“).
- `/data/meal_planner.db` resp. `/data/nutrition_tracker.db` and `/data/thumbs/` exist.
**Automated:** partial: `meal_planner/tests/test_addon.py::test_fits_home_assistant`, `meal_planner/tests/test_ui.py::test_app_starts_on_collections`

### X-INST-005 — Panel visible for non-admin users
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Both add-ons started; a non-admin HA user.
**Steps:**
1. Log in as the non-admin user (browser and Companion app).
**Expected:**
- Both sidebar entries are visible and open (`panel_admin: false`).
- In the Ernährungstagebuch → Profil the user sees „Angemeldet als <b>Name</b>“ with their own HA display name.
**Automated:** partial: `meal_planner/tests/test_addon.py::test_panel_is_visible_to_every_user`, `nutrition_tracker/tests/test_addon.py::test_panel_is_visible_to_every_user`

### X-INST-006 — Option labels and descriptions in German and English
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** HA user language German, then English.
**Steps:**
1. Open the Konfiguration tab of each add-on in German.
2. Switch the profile language to English and reload.
**Expected:**
- German labels exactly as in `translations/de.yaml`, e.g. „Anthropic-API-Key“, „Modell“, „Modell für einfache Aufgaben“, „Claude-Anfragen pro Person und Tag“, „Protokoll-Stufe“; Essensplaner also „Instagram-Session-ID“, „Instagram-Cookies“, „Instagram-Abruf aktuell halten“, „To-do-Liste in Home Assistant“, „Plan als Sensoren“.
- English labels from `en.yaml`, same set of keys; no option shows its raw key.
- The tracker's key description says „Optional. …“; the Essensplaner's says „Wird für die Rezept-Extraktion benötigt.“
**Automated:** none (manual only)

### X-INST-007 — Options schema rejects invalid values
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** Add-on installed.
**Steps:**
1. In YAML mode of Konfiguration set `claude_daily_limit: -1`, save.
2. Set `log_level: verbose`, save.
3. Essensplaner: set `update_ytdlp: "yes"` (string), save.
**Expected:**
- HA refuses each save with its own validation error (schema `int(0,)?`, `list(debug|info|warning|error)?`, `bool`); the stored options stay unchanged.
**Automated:** none (manual only)

### X-INST-008 — Essensplaner without API key: planner and list work, import says why it can't
**Priority:** P1   **Type:** Negative
**Applies to:** Essensplaner
**Preconditions:** `anthropic_api_key` empty, `claude_daily_limit: 1`; no request to Claude yet today; add-on restarted.
**Steps:**
1. Create a recipe by hand, plan it, open the Einkaufsliste.
2. Import a recipe from a link; tap „Importieren“ a second time.
3. In a product, read a package photo.
4. Enter the key, restart the add-on and import the link again.
**Expected:**
- Step 1 works fully.
- Step 2: the dialog says „Fehlgeschlagen: Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen“ both times (API: 503). Step 3 shows the same reason. No Claude call appears on KI-Nutzung.
- Step 4: the import works: attempts without a key don't count towards `claude_daily_limit`.
**Automated:** partial: `meal_planner/tests/test_api.py::test_without_api_key_claude_requests_dont_count`, `meal_planner/tests/test_claude.py::test_a_route_without_key_is_refused_before_counting`, `meal_planner/tests/test_claude.py::test_without_key_nothing_is_called`

### X-INST-009 — Ernährungstagebuch without API key: AI calls refused, diary works
**Priority:** P1   **Type:** Functional
**Applies to:** Ernährungstagebuch
**Preconditions:** `anthropic_api_key` empty; add-on restarted.
**Steps:**
1. Scan a barcode / search Open Food Facts, add an entry.
2. Open Profil.
3. Try to estimate a general food or read a package photo (if offered).
**Expected:**
- Scanning, Open Food Facts and diary work.
- Profil still shows the „KI-Nutzung und Kosten“ row, so past calls and costs stay visible (BUG-033).
- No Claude call is made; any AI action that is reachable answers with „Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen“.
**Automated:** partial: `nutrition_tracker/tests/test_api.py::test_without_api_key_the_model_is_not_called`, `nutrition_tracker/tests/test_ui.py::test_usage_page_from_profil` (the row)

### X-INST-010 — Invalid API key gives a German message
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** `anthropic_api_key: sk-ant-invalid`, add-on restarted.
**Steps:**
1. Essensplaner: import a recipe from a web link.
2. Ernährungstagebuch: read a package photo.
**Expected:**
- Essensplaner import job ends with „Der Anthropic-API-Key wird nicht angenommen. Bitte in der Add-on-Konfiguration prüfen.“
- Tracker shows a German error, never Anthropic's English text. (See X-AI-012 for the 502 caveat.)
**Automated:** partial: `meal_planner/tests/test_claude.py::test_api_errors_reach_the_ui_in_german`

### X-INST-011 — Empty `model` follows the add-on's default
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** `model` empty, `model_simple` = `claude-haiku-5-5`, valid key.
**Steps:**
1. Open KI-Nutzung.
**Expected:**
- Text „Modelle: sonnet-5-5, für einfache Aufgaben haiku-5-5.“ (prefix `claude-` dropped).
- Setting `model: claude-sonnet-5-5` (a past default) shows the same; it keeps following the default after future updates.
**Automated:** `meal_planner/tests/test_claude.py::test_an_empty_or_past_default_option_follows_the_current_default`

### X-INST-012 — Empty `model_simple` uses the main model for simple tasks
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** `model_simple` cleared (empty string) in YAML mode, restart.
**Steps:**
1. Open KI-Nutzung; trigger a simple call (Essensplaner: „Zeiten und Nährwerte“; tracker: estimate a general food).
**Expected:**
- Header reads „Modelle: sonnet-5-5, für einfache Aufgaben sonnet-5-5.“
- The new call in „Letzte Aufrufe“ shows model `sonnet-5-5`.
**Automated:** `meal_planner/tests/test_claude.py::test_model_simple_empty_means_the_main_model`

### X-INST-013 — A model chosen on purpose stays; an unknown one falls back
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** Valid key.
**Steps:**
1. Set `model: claude-haiku-5-5`, restart, import/read one item.
2. Set `model: claude-does-not-exist`, restart, import/read one item; open KI-Nutzung; check the log.
**Expected:**
- Step 1: call shows model `haiku-5-5`.
- Step 2: the call succeeds with `claude-sonnet-5-5`; log warning `model claude-does-not-exist not found (...); using claude-sonnet-5-5 instead, please change the add-on option`; KI-Nutzung shows the alert „Das eingestellte Modell claude-does-not-exist gibt es bei Anthropic nicht (mehr). Bis zum nächsten Neustart wird claude-sonnet-5-5 verwendet. …“.
**Automated:** `meal_planner/tests/test_claude.py::test_a_model_chosen_on_purpose_stays`, `meal_planner/tests/test_claude.py::test_a_model_the_api_doesnt_know_is_replaced_by_the_default`, `meal_planner/tests/test_ui.py::test_usage_page_names_a_replaced_model`

### X-INST-014 — `claude_daily_limit` applied per person
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** `claude_daily_limit: 2`, restart, valid key.
**Steps:**
1. As one HA user, run three Claude actions (e.g. three package photos).
2. As a second HA user, run one action.
3. Set the limit to 0, restart, run several.
**Expected:**
- Third action of user 1 answers 429 with „Für heute sind die 2 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“
- User 2 is not affected.
- With 0 there is no daily cap (only the per-minute limit, see X-AI-009).
**Automated:** `meal_planner/tests/test_claude.py::test_actions_per_day_are_capped_in_the_database`, `meal_planner/tests/test_claude.py::test_no_daily_cap_with_zero`, `nutrition_tracker/tests/test_api.py::test_claude_actions_are_capped_per_person`

### X-INST-015 — `log_level` controls the log
**Priority:** P3   **Type:** Functional
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. With `log_level: info`, open the app and click around; read the log.
2. Set `debug`, restart, repeat.
3. Set `error`, restart.
**Expected:**
- info: no line per HTTP request (uvicorn access at WARNING).
- debug: one access line per request.
- error: no info lines at start (e.g. no „Instagram login: …“ in the Essensplaner).
**Automated:** `meal_planner/tests/test_api.py::test_log_level_option`, `nutrition_tracker/tests/test_api.py::test_log_level_option`

### X-INST-016 — Broken `/data/options.json` falls back to defaults
**Priority:** P3   **Type:** Negative
**Applies to:** both
**Preconditions:** Shell access to the add-on container (`docker exec`).
**Steps:**
1. Replace `/data/options.json` with `not json` (or a JSON list `[]`) and restart the container directly with `docker restart` (the Supervisor would rewrite it on a normal start).
**Expected:**
- The add-on starts with defaults; log line `/data/options.json not readable, using the defaults: …` (resp. `… holds no options, using the defaults`).
**Automated:** `meal_planner/tests/test_api.py::test_broken_options_are_logged`, `nutrition_tracker/tests/test_api.py::test_broken_options_are_logged`

### X-INST-017 — Instagram login options reported at start
**Priority:** P3   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** none.
**Steps:**
1. Set `instagram_cookies: /share/missing.txt`, restart, read the log.
2. Put a cookies file at `/addon_configs/<hash>_meal_planner/instagram_cookies.txt`, clear the option, restart.
3. Set `instagram_sessionid` to a value, restart.
**Expected:**
- 1: warning `Instagram login not usable: Cookie-Datei /share/missing.txt nicht gefunden`.
- 2: `Instagram login: cookie file /config/instagram_cookies.txt`.
- 3: `Instagram login: session ID` (session ID wins); clearing it again removes `/data/instagram_session.txt`.
**Automated:** `meal_planner/tests/test_api.py::test_session_id_becomes_cookie_file_and_wins`, `meal_planner/tests/test_api.py::test_import_names_missing_cookie_file`, `meal_planner/tests/test_api.py::test_cleared_session_id_removes_cookie_file`

### X-INST-018 — Switching off background options
**Priority:** P3   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** none.
**Steps:**
1. Set `plan_sensors: false`, `update_ytdlp: false`, restart.
**Expected:**
- `sensor.essensplaner_heute` / `_morgen` are not updated anymore; no yt-dlp update lines in the log at start.
- The app itself works unchanged.
**Automated:** none (manual only)

### X-INST-019 — Health check answers and the container is healthy
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** Both started; host shell.
**Steps:**
1. `docker inspect --format '{{.State.Health.Status}}' addon_<hash>_meal_planner` (and `_nutrition_tracker`) after 60 s.
2. From inside the container: `curl -s http://127.0.0.1:8099/api/health` (tracker: 8100).
3. Enable the add-on's watchdog; kill the uvicorn process inside the container.
**Expected:**
- Status `healthy` (Docker `HEALTHCHECK` every 30 s, timeout 10 s, start period 60 s, 3 retries).
- Body `{"ok":true}`, header `X-Addon-Version: 0.42.3` (resp. `0.15.3`), not `dev`.
- With watchdog on, the Supervisor restarts the add-on.
**Automated:** partial: `meal_planner/tests/test_security.py::test_the_watchdog_reaches_the_health_check`, `nutrition_tracker/tests/test_security.py::test_the_watchdog_reaches_the_health_check`

### X-INST-020 — The app sees the container environment (TZ, Supervisor token)
**Priority:** P2   **Type:** Regression
**Applies to:** both
**Preconditions:** HA time zone e.g. Europe/Berlin; test shortly after local midnight (00:00–02:00 local, which is still the previous day in UTC).
**Steps:**
1. Open the Essensplaner's planner; open the tracker's Übersicht.
2. Call `curl` from another container to `/api/meta` (see X-SEC-001).
**Expected:**
- „Heute“ is the local date, not UTC's.
- The foreign call gets 403 (proves `SUPERVISOR_TOKEN` reached the app via `/command/with-contenv`).
**Automated:** none (manual only)

### X-INST-021 — Ingress ports and slugs
**Priority:** P2   **Type:** Regression
**Applies to:** both
**Preconditions:** Both installed.
**Steps:**
1. Check add-on info (`ha addons info <slug>`).
**Expected:**
- Slugs end in `meal_planner` and `nutrition_tracker`; ingress ports 8099 (default) and 8100.
- Both run side by side without port conflict.
**Automated:** `meal_planner/tests/test_addon.py::test_slug_never_changes`, `meal_planner/tests/test_addon.py::test_the_default_ingress_port`, `nutrition_tracker/tests/test_addon.py::test_slug_and_port_differ_from_the_essensplaner`

### X-INST-022 — AppArmor profile loaded and app fully functional under it
**Priority:** P2   **Type:** Security
**Applies to:** both
**Preconditions:** HA OS (AppArmor enabled).
**Steps:**
1. Add-on Info tab: check the security rating / AppArmor flag.
2. On the host: `aa-status | grep -E "meal_planner|nutrition_tracker"`.
3. Use every write path: save recipe with photo, backup download/restore, Essensplaner yt-dlp update at start; tracker product photo.
4. In the container try `mount -t tmpfs none /mnt`.
**Expected:**
- Profiles `meal_planner` and `nutrition_tracker` are in enforce mode.
- All step 3 actions succeed; no `apparmor="DENIED"` lines in `dmesg`/host journal for the add-on.
- Step 4 is denied.
**Automated:** none (manual only)

### X-INST-023 — Required Supervisor/HA permissions as declared
**Priority:** P3   **Type:** Security
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Read the add-on Info tab (permissions/rating).
**Expected:**
- Both: `hassio_api` (default role), `homeassistant_api`, ingress, `mqtt:want`, `backup: cold`; Essensplaner also maps `addon_config` and `share` read-only. No host network, no privileged flags.
**Automated:** partial: `meal_planner/tests/test_addon.py::test_supervisor_api_to_find_the_other_add_on`, `nutrition_tracker/tests/test_addon.py::test_supervisor_api_to_find_the_other_add_on`

### X-INST-024 — Changelog shown for the installed version
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Open the add-on's changelog in the store.
**Expected:**
- Top entry is `0.42.3` resp. `0.15.3`, in English.
**Automated:** `meal_planner/tests/test_addon.py::test_changelog_has_entry_for_current_version`, `nutrition_tracker/tests/test_addon.py::test_changelog_has_entry_for_current_version`
