# AI usage and limits (KI-Nutzung)

**Scope:** The KI-Nutzung page both apps share (`shared/app/claude_calls.py`, `shared/app/routes/usage.py`, `shared/app/static/js/views/usage.js`, decisions 0051, 0083) and the shared Claude rules in `shared/app/claude.py` (models per purpose, per-person limits, calls at once, German errors, decision 0050). Which feature triggers which call is covered by the per-app plans.

**Preconditions / test data**
- Both add-ons with a valid API key and default models (`model` empty, `model_simple` = `claude-haiku-5-5`).
- Location: Essensplaner → Sammlungen → ⋮ → „KI-Nutzung und Kosten“; Tracker → Profil → „KI-Nutzung und Kosten“ (only with a key).
- Ways to cause calls: Essensplaner recipe import (purpose recipe), „Zeiten und Nährwerte“ (facts), ingredient values (ingredients), package photo (product), barcode photo (barcode), tidy, categories; tracker package photo (product), barcode photo, estimate a general food (food).
- `sqlite3` access to `/data/<db>` to seed `claude_calls` rows for edge cases.
- List prices in code (USD per million tokens, input/output): `claude-sonnet-5-5` 2.00/10.00, `claude-haiku-5-5` 0.10/0.50.

---

### X-AI-001 — Empty page before any call
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** Fresh install with key.
**Steps:**
1. Open KI-Nutzung.
**Expected:**
- Heading „KI-Nutzung“ with back button (`aria-label="Zurück"`), intro text „Jeder Aufruf von Claude mit seinen Tokens. Die Kosten sind zum Listenpreis von Anthropic geschätzt; …“ and „Modelle: sonnet-5-5, für einfache Aufgaben haiku-5-5.“
- „Pro Monat“ shows „Noch keine Aufrufe.“; no „Letzte Aufrufe“ section.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_usage_page_lists_the_calls`, `nutrition_tracker/tests/test_ui.py::test_usage_page_from_profil`

### X-AI-002 — A call is listed with purpose, model, tokens and cost
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Import one recipe (Essensplaner) / read one package photo (tracker).
2. Open KI-Nutzung.
**Expected:**
- „Letzte Aufrufe“ row: purpose „Rezept-Import“ / „Packungsfoto“; note `<d.m., HH:MM> · sonnet-5-5 · <input> + <output> Tokens`; cost in cents with two decimals, e.g. „1,85 ¢“ (German decimal comma).
- „Pro Monat“: current month in German („Dezember 2026“), „1 Aufruf · N Tokens Eingabe, M Ausgabe“, cost in dollars „0,02 $“.
- Cost equals input×2.00/1e6 + output×10.00/1e6 USD; input includes cache tokens.
**Automated:** `meal_planner/tests/test_claude_calls.py::test_cost_at_list_price`, `meal_planner/tests/test_claude_calls.py::test_tokens_count_the_cache_as_input`, `meal_planner/tests/test_api.py::test_claude_usage_lists_the_calls`

### X-AI-003 — Purposes are labelled in German
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Calls of each purpose made (seed rows if needed).
**Steps:**
1. Open KI-Nutzung.
**Expected:**
- Labels: recipe „Rezept-Import“, facts „Zeiten und Nährwerte“, ingredients „Zutatenwerte“, product „Packungsfoto“, barcode „Strichcode-Foto“, food „Lebensmittel geschätzt“, tidy „Zutaten aufgeräumt“, categories „Kategorien zugeordnet“.
- Simple purposes (facts, ingredients, barcode, food, tidy, categories) show model `haiku-5-5`; recipe and product `sonnet-5-5`.
**Automated:** `meal_planner/tests/test_claude.py::test_every_purpose_is_known`, `meal_planner/tests/test_claude.py::test_the_tool_picks_model_and_settings`

### X-AI-004 — Unknown model shown without price
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** `model: claude-opus-x` that exists for the key but has no entry in `PRICES`, or seed a row: `INSERT INTO claude_calls(at,purpose,model,input_tokens,output_tokens,ok) VALUES(datetime('now'),'recipe','claude-other-1',1000,200,1)`.
**Steps:**
1. Open KI-Nutzung.
**Expected:**
- The call's cost reads „Preis unbekannt“.
- If the month has other priced calls, the month total shows their sum followed by „ +“ (e.g. „0,02 $ +“); if no call of the month had a price, „Preis unbekannt“.
**Automated:** `meal_planner/tests/test_claude_calls.py::test_a_model_without_price_is_counted_but_marked`

### X-AI-005 — Dated model ids get the base model's price
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** `model: claude-sonnet-5-5-20261201` (or seed a row with that model).
**Steps:**
1. Make/seed a call; open KI-Nutzung.
**Expected:**
- Priced as `claude-sonnet-5-5` (prefix match); model shown as `sonnet-5-5-20261201`.
**Automated:** `meal_planner/tests/test_claude_calls.py::test_cost_at_list_price`

### X-AI-006 — Batch calls cost half
**Priority:** P3   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** Run „Zeiten und Nährwerte“ for all recipes through the batch API (see Essensplaner plan) and wait for it to finish.
**Steps:**
1. Open KI-Nutzung.
**Expected:**
- Rows with model `haiku-5-5 (Batch)`; cost half of the same tokens at list price.
**Automated:** `meal_planner/tests/test_claude_calls.py::test_a_batch_call_costs_half`, `meal_planner/tests/test_claude.py::test_batch_results_are_read_and_logged_at_half_price`

### X-AI-007 — Failed answer marked, unanswered call not logged
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Read a photo of something that isn't a package (Claude answers without the tool call → error).
2. Block outbound internet and try an import.
**Expected:**
- 1: listed with „ · ohne Ergebnis“ and its cost (tokens were billed).
- 2: nothing listed (the API never answered, cost nothing).
**Automated:** `meal_planner/tests/test_claude.py::test_every_answered_call_is_logged`, `meal_planner/tests/test_claude.py::test_a_call_that_never_got_an_answer_is_not_logged`

### X-AI-008 — List limits and retention
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** Seed 150 rows this month and one row 401 days ago, plus one row 13 months ago with sqlite3.
**Steps:**
1. Make one real call (logging prunes); open KI-Nutzung.
**Expected:**
- „Letzte Aufrufe“ lists exactly 100 rows, newest first.
- The row older than 400 days is deleted; months are listed newest first and add up across models.
**Automated:** `meal_planner/tests/test_claude_calls.py::test_old_calls_go_and_only_the_latest_are_listed`, `meal_planner/tests/test_claude_calls.py::test_months_add_up_across_models`

### X-AI-009 — Per-minute limit per person
**Priority:** P2   **Type:** Negative
**Applies to:** both
**Preconditions:** `claude_daily_limit: 0`.
**Steps:**
1. As Anna trigger 11 Claude actions within one minute (e.g. barcode photos in the tracker).
2. As Ben trigger one immediately.
3. Wait 60 s, retry as Anna.
**Expected:**
- 11th answers 429 „Zu viele Anfragen an Claude in kurzer Zeit. Bitte eine Minute warten.“
- Ben is not blocked; Anna works again after the minute.
**Automated:** `meal_planner/tests/test_claude.py::test_actions_per_minute_are_limited_per_person`, `meal_planner/tests/test_claude.py::test_a_route_answers_429`

### X-AI-010 — Daily limit counts in the database and resets next day
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** `claude_daily_limit: 3`.
**Steps:**
1. Use 3 actions; restart the add-on; try a 4th.
2. Next day (or change the server date in a test system) try again.
**Expected:**
- After restart the 4th is still refused with „Für heute sind die 3 Anfragen an Claude aufgebraucht (Grenze in der Add-on-Konfiguration). Morgen geht es weiter.“
- Next day it works; old days are removed from `claude_usage`.
**Automated:** `meal_planner/tests/test_claude.py::test_actions_per_day_are_capped_in_the_database`, `meal_planner/tests/test_claude.py::test_only_today_is_kept`

### X-AI-011 — Shared links in the Essensplaner count as their own person
**Priority:** P3   **Type:** Functional
**Applies to:** Essensplaner
**Preconditions:** `claude_daily_limit: 2`; Companion app share set up.
**Steps:**
1. Use up the limit as Anna in the app.
2. Share an Instagram link to HA from the phone.
**Expected:**
- The shared import still runs (shared links count together as one separate person).
**Automated:** `meal_planner/tests/test_api.py::test_shared_links_count_as_their_own_person`

### X-AI-012 — Claude errors reach the UI in German
**Priority:** P1   **Type:** Negative
**Applies to:** both
**Preconditions:** Variants: invalid key; key without access to the model; Anthropic rate limit/credit exhausted; oversize/unreadable image.
**Steps:**
1. Essensplaner: import (background job) and read a package photo (direct request).
2. Tracker: read a package photo.
**Expected:**
- Messages: „Der Anthropic-API-Key wird nicht angenommen. Bitte in der Add-on-Konfiguration prüfen.“, „Der Anthropic-API-Key darf dieses Modell nicht nutzen. …“, „Das Kontingent bei Anthropic ist gerade erschöpft. Bitte später noch einmal versuchen.“, „Claude hat die Anfrage abgelehnt, etwa ein Bild, das zu groß oder nicht lesbar ist.“, „Claude hat nicht rechtzeitig geantwortet. Bitte noch einmal versuchen.“
- For photo reading the route wraps them: „Die Fotos konnten nicht gelesen werden: <message>“ / „Das Foto konnte nicht gelesen werden: <message>“.
- Record what the UI actually shows for the photo cases (see note).
**Automated:** `meal_planner/tests/test_claude.py::test_api_errors_reach_the_ui_in_german`, `meal_planner/tests/test_claude.py::test_api_errors_through_the_real_sdk_reach_the_ui_in_german`
**Note:** Likely bug: these routes answer HTTP 502 (`meal_planner/app/routes/products.py:78,90`, `routes/imports.py:53`, `routes/cleanup.py:18`, `nutrition_tracker/app/routes/products.py:123`), and the shared `api.js` treats 502 as "offline" (`OFFLINE_STATUS = [401, 502, 503, 504]`), so the German detail is probably replaced by the offline state „Keine Verbindung zu Home Assistant“.

### X-AI-013 — Too many calls at once
**Priority:** P3   **Type:** Edge case
**Applies to:** both
**Preconditions:** Four slow Claude actions running at the same time (four devices importing long pages).
**Steps:**
1. Start a fifth action on another device.
**Expected:**
- The fifth waits up to 60 s for a free place; if none frees, „Claude ist gerade ausgelastet. Bitte gleich noch einmal versuchen.“; other app functions stay responsive.
**Automated:** `meal_planner/tests/test_claude.py::test_calls_at_once_are_limited`, `meal_planner/tests/test_claude.py::test_a_failed_call_frees_its_place`

### X-AI-014 — The page is the add-on's, not a person's
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** Anna and Ben each made calls.
**Steps:**
1. Open KI-Nutzung as Anna and as Ben.
**Expected:**
- Both see the same list with all calls; no person names in the rows.
**Automated:** `nutrition_tracker/tests/test_api.py::test_claude_usage_is_the_add_ons_not_a_persons`

### X-AI-015 — Replaced model warning until restart
**Priority:** P2   **Type:** Functional
**Applies to:** both
**Preconditions:** `model: claude-gone-1` (unknown to the API).
**Steps:**
1. Make a call; open KI-Nutzung.
2. Clear `model`, restart; open KI-Nutzung.
**Expected:**
- 1: alert (`role="alert"`) „Das eingestellte Modell claude-gone-1 gibt es bei Anthropic nicht (mehr). Bis zum nächsten Neustart wird claude-sonnet-5-5 verwendet. Bitte in der Add-on-Konfiguration das Feld leeren oder ein anderes Modell eintragen.“; header shows „Modelle: sonnet-5-5, …“; the call row shows `sonnet-5-5`.
- 2: no alert.
- If the default itself is unknown: German error „Das eingestellte Modell gibt es nicht. Bitte das Modell in der Add-on-Konfiguration prüfen.“
**Automated:** `meal_planner/tests/test_ui.py::test_usage_page_names_a_replaced_model`, `meal_planner/tests/test_claude.py::test_the_default_model_unknown_is_a_german_error`

### X-AI-016 — Same page in both apps, back navigation
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Open KI-Nutzung in each app; use the back button and the system back gesture.
**Expected:**
- Identical layout and texts; back returns to Sammlungen (Essensplaner) / Profil (tracker), with that tab highlighted in the navigation.
**Automated:** partial: `meal_planner/tests/test_shared.py::test_shared_file_is_the_same_in_both_add_ons`, `nutrition_tracker/tests/test_ui.py::test_usage_page_from_profil`

### X-AI-017 — Pictures accepted by type
**Priority:** P3   **Type:** Negative
**Applies to:** both
**Preconditions:** A BMP or HEIC image.
**Steps:**
1. Send it where photos are read by Claude (e.g. import from a photo in the Essensplaner).
**Expected:**
- „Das Bild ist kein JPEG, PNG, GIF oder WebP.“; no call logged.
**Automated:** `meal_planner/tests/test_claude.py::test_other_pictures_are_refused_in_german`
