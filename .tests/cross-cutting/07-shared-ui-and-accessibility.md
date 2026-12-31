# Shared UI behaviour and accessibility

**Scope:** What both apps must do the same way because it comes from the shared frontend (`shared/app/static/js/ui.js`, `theme.js`, `api.js`, `format.js`, `css/base.css`; decisions 0019, 0020, 0058, 0076, 0083, 0086): following the HA theme, safe areas, the back gesture with sheets/questions/subpages, `ask()` and `toast()` with undo, loading/error/offline states, keyboard and screen-reader access, phone vs desktop layout, German texts and German validation messages (`validation.py`). Screen-specific behaviour is in the per-app plans; here pick one representative screen per app.

**Preconditions / test data**
- Both add-ons started, with some data (recipes, plan, list; diary entries, products).
- Clients: Chrome/Edge desktop (window ≥ 1200 px), Android Companion app, iOS Companion app (iPhone with home indicator), desktop browser at 390 px width (dev tools device mode).
- HA themes: default light, default dark, and one custom theme with a distinct `primary-color` (e.g. from HACS) in the user profile.
- A screen reader (TalkBack, VoiceOver or NVDA) for the accessibility cases.

---

### X-UI-001 — Follows HA light and dark mode
**Priority:** P1   **Type:** UX
**Applies to:** both
**Preconditions:** Profile theme „Auto“, OS in light mode.
**Steps:**
1. Open each app; switch the OS / HA profile to dark mode while the app stays open.
**Expected:**
- Colors switch immediately without reload; `<html data-theme="dark">`; native controls (select, scrollbars, date picker) dark too.
- No hard-coded white/black areas; text readable in both modes.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_follows_home_assistant_theme`, `meal_planner/tests/test_frontend.py::test_colors_and_safe_areas_come_from_the_theme_block`, `nutrition_tracker/tests/test_frontend.py::test_colors_and_safe_areas_come_from_the_theme_block`

### X-UI-002 — Custom HA theme colors
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Custom theme with distinct primary/accent/card colors.
**Steps:**
1. Select the theme in the HA profile; open both apps.
**Expected:**
- Buttons, chips, nav highlight use the theme's `--primary-color`; cards `--card-background-color`; errors `--error-color`. Both apps look consistent with each other and with HA.
**Automated:** none (manual only)

### X-UI-003 — Default theme outside HA
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** Local dev run (`uvicorn`), opened directly (no HA iframe).
**Steps:**
1. Open with OS light, then dark.
**Expected:**
- HA's default light/dark fallback colors from `base.css`; no console errors from `theme.js`.
**Automated:** `meal_planner/tests/test_ui.py::test_default_theme_outside_home_assistant`

### X-UI-004 — Navigation clear of the home indicator / notch
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** iOS Companion app on an iPhone with home indicator; Android with gesture navigation.
**Steps:**
1. Open each app; look at the bottom navigation and sticky action bars; open a sheet.
**Expected:**
- Navigation and sticky buttons sit above the home indicator (`--safe-bottom` from HA's insets); nothing hidden under the status bar.
**Automated:** `meal_planner/tests/test_ui.py::test_nav_keeps_clear_of_the_home_indicator_inside_home_assistant`, `meal_planner/tests/test_ui.py::test_sticky_actions_flush_with_the_bottom`, `nutrition_tracker/tests/test_ui.py::test_sticky_actions_flush_with_the_bottom`

### X-UI-005 — Back gesture closes a sheet, not the app
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** Android Companion app.
**Steps:**
1. Essensplaner: open a recipe (sheet); tracker: open the add dialog.
2. Use the system back gesture.
3. Back gesture again.
**Expected:**
- 2: the sheet closes, the page stays.
- 3: leaves the app / goes back in HA only now.
**Automated:** `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`, `nutrition_tracker/tests/test_ui.py::test_the_back_gesture_closes_the_add_dialog_and_subpages`

### X-UI-006 — Back gesture leaves a subpage to its tab
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Essensplaner: open a collection, Zutaten, Produkte und Nährwerte, KI-Nutzung (subpages of Sammlungen); tracker: Produkte und Nährwerte, KI-Nutzung (subpages of Profil).
2. Back gesture / browser back; also the in-page „Zurück“ button.
**Expected:**
- Returns to the owning tab (Sammlungen / Profil), highlighted in the nav, scrolled to the top of the new page.
**Automated:** `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`, `nutrition_tracker/tests/test_ui.py::test_the_back_gesture_closes_the_add_dialog_and_subpages`

### X-UI-007 — Stacked layers close one by one
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Open a subpage, then a sheet on it, then a question (e.g. delete → `ask()`).
2. Back three times.
3. Repeat, but close the sheet with „Schließen“/Escape/backdrop and then press back once.
**Expected:**
- 2: question closes (counts as „Abbrechen“), then the sheet, then the subpage.
- 3: after closing in-app, one back leaves the subpage (no "dead" back press).
**Automated:** partial: `meal_planner/tests/test_ui.py::test_the_back_gesture_closes_sheets_and_subpages`

### X-UI-008 — In-app questions instead of browser dialogs
**Priority:** P1   **Type:** UX
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Trigger a confirmation (Essensplaner: delete a collection → „Sammlung „X“ löschen? …“ with „Löschen“; tracker: a delete that asks).
2. Answer with „Abbrechen“, Escape, tap on the backdrop, then the confirm button.
3. Trigger a second question while one is open (where possible).
**Expected:**
- Styled dialog `#ask` with „Abbrechen“ (secondary) and the action button (red for destructive); focus starts on the action button; named by the question (`aria-labelledby="ask-text"`).
- Cancel/Escape/backdrop do nothing; confirm acts.
- A second question replaces the first, which counts as cancelled.
- Never a native `confirm()`/`alert()`.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_a_second_question_replaces_the_first`

### X-UI-009 — Toast with „Rückgängig“
**Priority:** P1   **Type:** Functional
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Essensplaner: remove a planned meal; tracker: delete a diary entry.
2. Tap „Rückgängig“ within 5 s; repeat and wait > 5 s.
3. Trigger two toasts in a row.
4. Open a sheet and trigger a toast from within it.
5. Delete something, open any sheet within the 5 s and tap „Rückgängig“; again, but close the sheet first.
**Expected:**
- Snackbar above the navigation with the message and „Rückgängig“; tapping restores the item and hides the toast.
- Default display 5 s (errors 8 s); a new toast replaces the old.
- With a sheet open the toast shows above it, over the sheet's buttons without covering them, and is clickable; it moves into a sheet or question that opens and back to the page when that closes, for the rest of its time.
- Screen readers announce it (`role="status"`, `aria-live="polite"`).
**Automated:** `meal_planner/tests/test_ui.py::test_remove_planned_meal_and_undo`, `nutrition_tracker/tests/test_ui.py::test_quick_entry_edit_and_delete_with_undo`, `nutrition_tracker/tests/test_ui.py::test_a_deletion_can_be_undone_with_a_sheet_open`, `meal_planner/tests/test_ui.py::test_a_toast_moves_into_a_sheet_and_back`, `nutrition_tracker/tests/test_ui.py::test_a_toast_moves_into_a_sheet_and_back`

### X-UI-010 — Loading, error and retry states
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Dev tools throttling; ability to make an API call fail (e.g. block `api/plan*` request URL in dev tools to get a failure, or stop the DB file access in a test system).
**Steps:**
1. Throttle to slow 3G; switch tabs.
2. Make the page's request answer 500.
**Expected:**
- 1: „Lädt …“ with spinner (`role="status"`) after a short delay; only the latest tapped tab is shown.
- 2: „Das hat nicht geklappt“ with the error message and a way to load again (`role="alert"`).
**Automated:** `meal_planner/tests/test_ui.py::test_an_error_shows_a_way_to_load_again`, `nutrition_tracker/tests/test_ui.py::test_an_error_shows_a_way_to_load_again`, `meal_planner/tests/test_ui.py::test_a_slow_page_shows_that_it_loads_and_starts_at_the_top`

### X-UI-011 — No connection and expired session
**Priority:** P1   **Type:** Negative
**Applies to:** both
**Preconditions:** none.
**Steps:**
1. Turn off the network; open a page that isn't available offline.
2. Let the HA session expire (or delete the ingress session cookie) and act.
**Expected:**
- 1: „Keine Verbindung“ page with an offline notice; offline-capable pages (shopping list, diary) show the status line „Offline. … (N warten)“ instead.
- 2: toast „Die Sitzung ist abgelaufen.“ with „Neu laden“ (60 s), at most once a minute.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_an_expired_session_offers_to_load_again`, `meal_planner/tests/test_ui.py::test_offline_changes_are_queued_and_synced`

### X-UI-012 — Cards and tiles open by keyboard
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Desktop browser, keyboard only.
**Steps:**
1. Tab through Sammlungen (collection tiles, recipe cards), Planer (meal cards), tracker diary rows.
2. Press Enter and Space on a focused card; press Enter on a button inside a card.
**Expected:**
- Every clickable element is reachable with Tab and has a visible focus ring; cards have `role="button"`, `tabindex="0"`.
- Enter and Space open the card (Space doesn't scroll); a button inside acts only for itself.
**Automated:** `meal_planner/tests/test_ui.py::test_cards_open_by_keyboard`

### X-UI-013 — Dialogs are named and focus starts on the heading
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Screen reader on.
**Steps:**
1. Open several sheets (recipe editor, product form, backup dialog „Sichern und wiederherstellen“).
2. Close with Escape.
3. Open another sheet from within a sheet (Essensplaner: ⋮ of a meal → „Reste einplanen“) with the keyboard.
**Expected:**
- The reader announces the dialog by its heading (`aria-labelledby` → first heading); focus starts on the heading, or on an `[autofocus]` field where present.
- Escape closes the sheet and removes its history entry.
- 3: the focus is on the new sheet's heading.
**Automated:** `meal_planner/tests/test_ui.py::test_a_dialog_is_named_after_its_heading_and_starts_there`, `meal_planner/tests/test_ui.py::test_the_keyboard_goes_on_in_the_next_sheet`, `nutrition_tracker/tests/test_ui.py::test_the_focus_stays_in_a_sheet_that_is_replaced`

### X-UI-014 — Icon-only buttons have labels
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Screen reader on, or dev tools accessibility tree.
**Steps:**
1. Check back („Zurück“), close („Schließen“), the add button (FAB), period navigation arrows, „Datum wählen“, ⋮ menu.
**Expected:**
- Each has `aria-label` and `title` in German; toggles have `aria-pressed`; segmented choices are a labelled group; no emoji used as icons.
**Automated:** partial: `meal_planner/tests/test_frontend.py::test_every_icon_used_exists`, `nutrition_tracker/tests/test_ui.py::test_the_add_dialog_choice_says_which_is_selected`

### X-UI-015 — Enter key labels on phone keyboards
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** Phone.
**Steps:**
1. Focus inputs that act on Enter (e.g. kcal field in „Wie viele kcal?“, add item on the list).
**Expected:**
- The keyboard's enter key shows "done"/"go" (`enterkeyhint`), and Enter performs the action.
**Automated:** `meal_planner/tests/test_frontend.py::test_inputs_that_act_on_enter_label_the_key`, `nutrition_tracker/tests/test_frontend.py::test_inputs_that_act_on_enter_label_the_key`

### X-UI-016 — Phone (390 px) layout
**Priority:** P1   **Type:** UX
**Applies to:** both
**Preconditions:** 390 px wide viewport (and Companion app on a real phone).
**Steps:**
1. Visit every tab and the main sheets in both apps.
**Expected:**
- No horizontal scrolling; bottom navigation with all tabs visible; sheets fit; long German words wrap; touch targets comfortably sized.
**Automated:** partial: `meal_planner/tests/test_screenshots.py`, `nutrition_tracker/tests/test_screenshots.py`

### X-UI-017 — Desktop layout
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** HA in a desktop browser ≥ 1200 px, sidebar open and collapsed.
**Steps:**
1. Visit every tab and open sheets.
**Expected:**
- Content uses the width sensibly (no stretched form fields across the screen), sheets centered as dialogs, navigation usable with mouse; both apps behave the same.
**Automated:** none (manual only)

### X-UI-018 — Double taps don't act twice
**Priority:** P2   **Type:** Edge case
**Applies to:** both
**Preconditions:** Slow network throttling.
**Steps:**
1. Double-tap buttons that create something (plan a recipe, copy a slot, favourite heart, „Gegessen?“).
2. Without throttling: double-tap „Anderes Rezept“ in the ⋮ of a planned meal, and the chip „Auf der Liste“.
**Expected:**
- The button is disabled while its request runs; only one item is created; after a failure the button is usable again and unchanged.
- 2: a double tap counts as one tap, although the button was drawn again in between: one swap; the recipe is off the list with „Rückgängig“, „Was brauchst du?“ doesn't open.
**Automated:** `nutrition_tracker/tests/test_ui.py::test_failed_requests_leave_the_heart_and_buttons_as_they_were`, `nutrition_tracker/tests/test_ui.py::test_js_only_the_second_tap_of_a_double_tap_is_ignored`, `meal_planner/tests/test_ui.py::test_a_double_tap_with_a_quick_answer_swaps_once`, `meal_planner/tests/test_ui.py::test_a_double_tap_with_a_quick_answer_takes_the_recipe_off_the_list`

### X-UI-019 — German everywhere, including validation errors
**Priority:** P1   **Type:** UX
**Applies to:** both
**Preconditions:** HA user language English (to make sure the apps stay German).
**Steps:**
1. Browse all tabs.
2. Send invalid data, e.g. Essensplaner recipe with servings 0 (`PUT api/recipes/<id>` or editor), ingredient amount -1; tracker product with EAN `123`, entry time `25:00`.
**Expected:**
- All UI text is German regardless of the HA language.
- Errors are German: `422 {"detail":"Ungültige Eingabe: Portionen"}`, „Ungültige Eingabe: Zutaten 1. Menge“, tracker „Ungültige Eingabe: EAN“ / „… Uhrzeit“ (fields named by their German label, list positions as „1.“); never pydantic's English text.
**Automated:** `meal_planner/tests/test_api.py::test_recipe_validation_errors_are_german`, `nutrition_tracker/tests/test_api.py::test_invalid_ean_is_refused_in_german`, `meal_planner/tests/test_product_data.py::test_validation_errors_name_the_fields_in_german`

### X-UI-020 — Number, date and money formats German
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** Browser locale English.
**Steps:**
1. Look at amounts (e.g. 1,5 kg), kcal with thousands („1.234“), dates in the planner/diary, KI-Nutzung costs.
2. Type decimals with a comma in amount fields.
**Expected:**
- Decimal comma and German date formats; comma input accepted.
**Automated:** partial: `meal_planner/tests/test_ui.py::test_js_amounts_and_formatting`, `nutrition_tracker/tests/test_ui.py::test_js_amounts_slots_and_search`

### X-UI-021 — Same component, same look in both apps
**Priority:** P3   **Type:** UX
**Applies to:** both
**Preconditions:** Both open side by side.
**Steps:**
1. Compare the product form (Produkte und Nährwerte → Von Hand), the KI-Nutzung page, the backup dialog, toasts, questions, the offline status line.
**Expected:**
- Same layout, wording and behaviour (shared `product-form.js`, `usage.js`, `ui.js`, `base.css`); only app-specific differences (e.g. tracker backup text „… und zwar zu dir; …“).
**Automated:** `meal_planner/tests/test_shared.py::test_shared_file_is_the_same_in_both_add_ons`, `nutrition_tracker/tests/test_shared.py::test_shared_file_is_the_same_in_both_add_ons`

### X-UI-022 — Every action in markup works
**Priority:** P3   **Type:** Regression
**Applies to:** both
**Preconditions:** Dev tools console open.
**Steps:**
1. Click through every button/menu entry of both apps.
**Expected:**
- No console error `unknown action …`; no toast with that text.
**Automated:** `meal_planner/tests/test_frontend.py::test_every_action_in_markup_is_registered`, `nutrition_tracker/tests/test_frontend.py::test_every_action_in_markup_is_registered`

### X-UI-023 — Slow actions show a busy spinner (feature 0006)
**Priority:** P2   **Type:** UX
**Applies to:** both
**Preconditions:** Phone with the Companion app; slow network (throttling, or a weak mobile connection); a screen reader for step 4; default light, dark and a custom theme.
**Steps:**
1. Tracker: „Eintragen“ → search a brand only Open Food Facts knows → tap a result.
2. Essensplaner: recipe editor with a new ingredient name (Claude sorts it) → „Speichern“; products page → scan a product → „Speichern“; „Aus Datei wiederherstellen“ with a large backup, then try to pick a second file meanwhile.
3. Tap a heart or a BLS food on a fast connection.
4. Repeat step 1 with TalkBack/VoiceOver on.
5. Watch „Suche bei Open Food Facts …“, „… wird gesucht …“, „Fotos werden gelesen …“, „Wird ermittelt …“ and the import notice; queue a change offline.
**Expected:**
- After a moment the tapped row or button shows a small turning spinner at full brightness (not pale), in place of its icon (a row: at its right end); the button doesn't change its width; the spinner is visible on primary and secondary buttons in every theme.
- A second restore can't start while one runs; when the answer comes the spinner goes away, also after an error (the message as before).
- Quick actions (step 3) show no spinner flash.
- The screen reader announces „Lädt …“ once while waiting.
- Waiting texts have the same spinner instead of the clock; queued, not yet sent things (offline status line, pending marks in diary, report, shopping list) keep the clock.
- With „Bewegung reduzieren“ (reduce motion) on, the spinner turns slowly.
**Automated:** partial: `nutrition_tracker/tests/test_ui.py::test_js_once_shows_the_busy_state_only_after_300_ms_and_clears_it`, `test_js_a_busy_element_is_shown_at_full_opacity_with_a_visible_spinner`, `test_picking_an_open_food_facts_result_shows_that_it_loads`, `meal_planner/tests/test_ui.py::test_saving_a_recipe_shows_that_it_works`, `test_a_restore_shows_that_it_works_and_cannot_start_twice`; the real phone, a real slow Open Food Facts and the screen reader announcement are manual only.
