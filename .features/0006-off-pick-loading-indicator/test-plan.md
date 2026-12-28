# Test plan: A visible busy state on slow actions (Open Food Facts pick first)

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

How "slow" is made: the UI tests hold the request in Playwright (`hold()` / `arrived()` in both `test_ui.py`) and only let it go (`fallback()`) or answer it (`fulfill(500 …)`) after the checks, so the 300 ms threshold never depends on timing. `once()` itself is tested in the tracker's `test_ui.py` only (`ui.js` is a shared file, byte-identical in both). The helper `waiting_look()` checks AC-9: the innermost `p`, `li`, `button`, `label`, `.chip` or `div` holding the waiting text contains one `.spinner` and no clock path (`icon('pending')`).

## Cases

| AC | Case | Kind | File | Test |
|---|---|---|---|---|
| AC-1 | `once()` with an `fn` of 100 ms: disabled while it runs, never `aria-busy`, no `.spinner`, no status text, also 400 ms after the end; result passed through. Checked together with AC-2 (alone it is today's behaviour) | JS | `nutrition_tracker/tests/test_ui.py` | `test_js_once_shows_the_busy_state_only_after_300_ms_and_clears_it` |
| AC-2 | slow `fn` (900 ms): at 150 ms not yet busy; at 550 ms `aria-busy="true"`, exactly one `.spinner`, a `role="status"` reads „Lädt …“; a second `once()` meanwhile returns `undefined` without running; after resolving: enabled, no attribute, no spinner, status empty, result 42 | JS | `nutrition_tracker/tests/test_ui.py` | same test |
| AC-2 | `fn` that rejects with „Kaputt“ after 700 ms: busy at 500 ms; the error passes through; afterwards everything cleared and enabled | JS | `nutrition_tracker/tests/test_ui.py` | same test |
| AC-3 | busy primary `.btn`, `.btn.secondary`, `.icon-btn`, result `.row` with `base.css`: computed opacity 1 while `:disabled`; spinner shown; its non-transparent border color is the element's `color` (currentColor) and not its background; on the buttons the icon is hidden and the button no wider; on the row the spinner sits in its right half (at the end) | JS | `nutrition_tracker/tests/test_ui.py` | `test_js_a_busy_element_is_shown_at_full_opacity_with_a_visible_spinner` |
| AC-3 | `prefers-reduced-motion: reduce`: the busy spinner's `animation-duration` is `2.4s` on all four | JS | `nutrition_tracker/tests/test_ui.py` | `test_js_the_busy_spinner_turns_slowly_with_reduced_motion` |
| AC-4 | „Eintragen“, Open Food Facts result „Vollmilch“ tapped, `POST api/products/off` held: the row is disabled, `aria-busy="true"`, one spinner, opacity 1; released: the amount form (`#fa`) opens, no spinner left | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_picking_an_open_food_facts_result_shows_that_it_loads` |
| AC-4 | the pick fails (Open Food Facts raises, add-on answers 502 „Open Food Facts antwortet nicht.“): busy while held, then the toast shows the message and the row is enabled without spinner or `aria-busy` | UI | `nutrition_tracker/tests/test_ui.py` | `test_a_failed_open_food_facts_pick_leaves_the_row_usable` |
| AC-5 | recipe editor, new recipe „Testsuppe“, `POST api/recipes` held: „Speichern“ disabled, busy, one spinner; answered 500 „Kaputt“: `#em` „Kaputt“, button enabled and idle; second try held, busy, released: the recipe opens (`dialog h3` „Testsuppe“) | UI | `meal_planner/tests/test_ui.py` | `test_saving_a_recipe_shows_that_it_works` |
| AC-6 | Ernährungstagebuch, Produkte → Von Hand „Skyr“ 63 kcal, `POST api/products`: 500 „Kaputt“ → `#pm` „Kaputt“, „Speichern“ idle; next try busy while held, then saved (`#pl` lists Skyr) | UI | `nutrition_tracker/tests/test_ui.py` | `test_saving_a_product_shows_that_it_works` |
| AC-6 | Essensplaner, Produkte und Nährwerte → Von Hand „Vollkornbrot“: busy while held; 500 → `#pm` „Kaputt“, idle; next try busy, then „Für welche Zutaten?“ | UI | `meal_planner/tests/test_ui.py` | `test_saving_a_product_shows_that_it_works` |
| AC-7 | „Importieren“ with one photo, `POST api/imports` held: `#ib` busy; 500 → `#m` „Fehlgeschlagen: Kaputt“, `#ib` idle; next try busy, then „„Omas Kuchen“ importiert.“ | UI | `meal_planner/tests/test_ui.py` | `test_importing_shows_that_it_works` |
| AC-7 | Essensplaner restore, `POST api/backup` held: `label.btn` „Aus Datei wiederherstellen“ `aria-busy="true"` with one spinner, `#bf` disabled (no second restore); 500 → `#bm` „Kaputt“, label idle, `#bf` enabled; next try busy, then toast „1 Rezept hinzugefügt.“ | UI | `meal_planner/tests/test_ui.py` | `test_a_restore_shows_that_it_works_and_cannot_start_twice` |
| AC-7 | Ernährungstagebuch restore, the same; toast „Wiederhergestellt: 1 Eintrag, 0 Rezepte, 0 Produkte, 0 Messwerte.“ | UI | `nutrition_tracker/tests/test_ui.py` | `test_a_restore_shows_that_it_works_and_cannot_start_twice` |
| AC-8 | `ui.js`, `base.css` (and `product-form.js`) identical in both add-ons and in `shared/` | static | `*/tests/test_shared.py` | `test_shared_file_is_the_same_in_both_add_ons` (existing) |
| AC-8 | no hard-coded color in `base.css` outside the theme block | static | `*/tests/test_frontend.py` | `test_colors_and_safe_areas_come_from_the_theme_block` (existing) |
| AC-9 | `icon('pending')` is left only for queued things: tracker `ui.js` 1 (offline status line), `views/diary.js` 1, `views/report.js` 2 | static | `nutrition_tracker/tests/test_frontend.py` | `test_the_clock_icon_marks_only_what_is_queued` |
| AC-9 | the same in the Essensplaner: `ui.js` 1, `views/shopping.js` 1 (no clock left in `collections.js`, `ingredients.js`, `recipe.js`) | static | `meal_planner/tests/test_frontend.py` | `test_the_clock_icon_marks_only_what_is_queued` |
| AC-9 | „Suche bei Open Food Facts …“ (search request held): spinner, no clock, text unchanged | UI | `nutrition_tracker/tests/test_ui.py` | `test_the_open_food_facts_search_shows_the_spinner_while_it_waits` |
| AC-9 | „40084060 wird gesucht …“ (shared product form, lookup held) | UI | `nutrition_tracker/tests/test_ui.py` | `test_a_barcode_being_looked_up_shows_the_spinner` |
| AC-9 | „Strichcode wird gelesen …“ (barcode photo, `POST api/products/barcode` held; then 422 → `#sm` without spinner) | UI | `nutrition_tracker/tests/test_ui.py` | `test_a_barcode_photo_being_read_shows_the_spinner` |
| AC-9 | „Fotos werden gelesen …“ (package photo, `POST api/products/read` held) | UI | `nutrition_tracker/tests/test_ui.py` | `test_package_photos_being_read_show_the_spinner` |
| AC-9 | „Werte werden geschätzt …“ (chip „„Zwetschgendatschi“ allgemein schätzen“, held): spinner in place of the chip's icon | UI | `nutrition_tracker/tests/test_ui.py` | `test_a_food_being_estimated_shows_the_spinner` |
| AC-9 | „Wird ermittelt …“ (chip „Zeiten und Nährwerte ermitteln“, `POST api/recipes/<id>/facts` held) | UI | `meal_planner/tests/test_ui.py` | `test_finding_times_and_nutrition_shows_the_spinner` |
| AC-9 | „Ein Rezept wird importiert …“ (import job waiting on an event) | UI | `meal_planner/tests/test_ui.py` | `test_the_import_notice_shows_the_spinner` |
| AC-9 | facts and tidy notices, running („… werden ermittelt … 1 von 3“, „Zutaten werden aufgeräumt … 1 von 3“) and batch („…: Anfragen werden vorbereitet …“), `GET api/facts` / `api/tidy` answered by the test | UI | `meal_planner/tests/test_ui.py` | `test_the_bulk_run_notices_show_the_spinner[running]`, `[batch]` |
| AC-9 | „Claude räumt die Zutaten auf …“ (editor „Aufräumen“, `POST api/recipes/tidy` held; then 500 → `#em`) | UI | `meal_planner/tests/test_ui.py` | `test_tidying_in_the_editor_shows_the_spinner` |

Not applicable here (frontend only, no data): migration, backup content, per-person isolation, the other add-on, German number formats. Offline: a request that fails as offline runs through the same `finally` as the rejecting `fn` of AC-2, so it is covered there.

Count per AC: AC-1 1 (shared with AC-2), AC-2 1, AC-3 2, AC-4 2, AC-5 1, AC-6 2, AC-7 3, AC-8 0 new (2 existing), AC-9 2 static + 10 UI (11 cases with the parametrisation).

Per file: `nutrition_tracker/tests/test_ui.py` 12, `nutrition_tracker/tests/test_frontend.py` 1, `meal_planner/tests/test_ui.py` 8 (9 cases), `meal_planner/tests/test_frontend.py` 1.

## Existing tests changed

None.

## Manual checks

- The look on a real phone in light, dark and a custom theme, the spinner at full brightness, no width jump, reduce motion: [.tests/cross-cutting/07-shared-ui-and-accessibility.md](../../.tests/cross-cutting/07-shared-ui-and-accessibility.md) X-UI-023.
- The screen reader announcing „Lädt …“ (TalkBack/VoiceOver): X-UI-023.
- A real slow or unreachable Open Food Facts in HA: [.tests/ernaehrungstagebuch/04-adding-food.md](../../.tests/ernaehrungstagebuch/04-adding-food.md) NT-ADD-032.

## Expected failures before the implementation

```
nutrition_tracker -m ui (12 new, all fail):
test_js_once_shows_the_busy_state_only_after_300_ms_and_clears_it   slowBusy/failBusy: busy None, spinners 0, status [] (want 'true', 1, ['Lädt …'])
test_js_a_busy_element_is_shown_at_full_opacity_with_a_visible_spinner   primary: opacity '0.5' != '1', no spinner
test_js_the_busy_spinner_turns_slowly_with_reduced_motion           durations None != '2.4s' (no spinner)
test_picking_an_open_food_facts_result_shows_that_it_loads          row disabled, aria-busy None != 'true'
test_a_failed_open_food_facts_pick_leaves_the_row_usable            row disabled, aria-busy None != 'true'
test_saving_a_product_shows_that_it_works                           second try: Speichern disabled, aria-busy None
test_a_restore_shows_that_it_works_and_cannot_start_twice           label.btn aria-busy None
test_the_open_food_facts_search_shows_the_spinner_while_it_waits    {'spinner': 0, 'clock': True}
test_a_barcode_being_looked_up_shows_the_spinner                    {'spinner': 0, 'clock': False}
test_a_barcode_photo_being_read_shows_the_spinner                   {'spinner': 0, 'clock': False}
test_package_photos_being_read_show_the_spinner                     {'spinner': 0, 'clock': False}
test_a_food_being_estimated_shows_the_spinner                       {'spinner': 0, 'clock': False}

meal_planner -m ui (8 new, 9 cases, all fail):
test_saving_a_recipe_shows_that_it_works                            Speichern disabled, aria-busy None
test_saving_a_product_shows_that_it_works                           Speichern disabled, aria-busy None
test_importing_shows_that_it_works                                  #ib disabled, aria-busy None
test_a_restore_shows_that_it_works_and_cannot_start_twice           label.btn aria-busy None
test_finding_times_and_nutrition_shows_the_spinner                  {'spinner': 0, 'clock': True}
test_the_import_notice_shows_the_spinner                            {'spinner': 0, 'clock': True}
test_the_bulk_run_notices_show_the_spinner[running|batch]           {'spinner': 0, 'clock': True} (facts notice)
test_tidying_in_the_editor_shows_the_spinner                        {'spinner': 0, 'clock': False}

offline suites (1 new each, fails):
nutrition_tracker test_the_clock_icon_marks_only_what_is_queued     extra {'views/add.js': 1}
meal_planner test_the_clock_icon_marks_only_what_is_queued          extra {'views/collections.js': 3, 'views/ingredients.js': 2, 'views/recipe.js': 1}
```

Existing tests: Essensplaner 895 passed, 1 skipped; Ernährungstagebuch 444 passed (only the new static test fails in each). UI tests: run with Edge: Ernährungstagebuch 103 passed, 12 failed (the new ones); Essensplaner 124 passed, 9 failed (the new ones). `ruff check .`: clean.
