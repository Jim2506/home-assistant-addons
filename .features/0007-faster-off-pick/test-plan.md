# Test plan: A faster Open Food Facts pick

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

## The interface the implementation must provide

The tests go through the API and stub `requests.get`. Only two new names are assumed, both in `shared/app/product_data.py`:

| Name | Meaning |
|---|---|
| `PICTURE_WAIT = 1.5` | Seconds an answer waits for the picture. Read at call time: tests set it to 0.1. |
| `wait_for_pictures(timeout) -> bool` | Waits at most `timeout` seconds until no picture is loading or being stored in the background. `True`: none is; `False`: one still is after that time (`wait_for_pictures(0)` only asks). A download counts from before the answer until its row and file are written, or until it failed or missed its deadline; one given up at its deadline no longer counts, even if its request still hangs. |

Existing names the tests rely on:

- The late store calls `product_data.store_product_image(c, pid, data)` inside its `tx()`, as a global of the module. An error there is logged with its text (`log.exception` or similar).
- `off.OFF_DEADLINE_S` stays the limit for the download in the background too.
- `off.lookup_off`, `off.search_off`, `off.CACHE_S`, `off.PER_MINUTE` and `off.forget()` keep their meaning; `forget()` also forgets the drafts kept from a search.
- `routes/products.py` (both) and `catalog.py` keep using `jpeg_of` for `PUT` and `product_here`: the tests of BUG-144 and BUG-085 patch it there.

**Ids are reused in the Essensplaner.** The analysis (Risks) says they never are. That is true for the tracker's `products` (migration 4), not for the Essensplaner's: SQLite gives the id of the deleted newest product to the next one. "The product still exists and has no picture" is therefore not enough there; `test_a_product_deleted_meanwhile_stays_deleted[another-saved-after-it]` fails if the picture lands on the next product. How to prevent it (e.g. deleting a product ends its download, or a migration to `AUTOINCREMENT`) is the implementer's choice; a migration needs its own test in `test_migrations.py`.

## How the tests are built

- `shared/tests/open_food_facts.py` (new shared helper, no tests in it): `OpenFoodFacts` takes the place of `requests.get`, counts searches, product reads and pictures, and holds pictures behind an event until `let_pictures_come()`. Fixtures `open_food_facts` and `slow_picture` (held, `PICTURE_WAIT` 0.1), imported by both `conftest.py`.
- `answer_without_picture(request, within)` runs a request while the picture is held. If the answer waits for it, the picture is let through and the test fails with "it waited for the picture". No sleeps decide a result; the limits are 3 s where the criterion says so, else 5 s for an answer that waits 0.1 s.
- **No picture runs into the next test:** the autouse fixture `no_picture_left` in both `conftest.py` calls `wait_for_pictures()` after each test, before the test's database is taken away. While the hook doesn't exist it does nothing.

## Cases

"Guard": passes today and must keep passing. "Both" is a shared test, run in each add-on's suite (`shared/tests/`).

| AC | Case | Kind | File | Test | Today |
|---|---|---|---|---|---|
| AC-1 | search, then pick: 0 product reads; EAN, name, brand, quantity, package weight, portions, source and nutrients as listed | API | `nutrition_tracker/tests/test_api.py` | `test_a_pick_is_saved_from_the_search_result` | fails |
| AC-1, AC-2 | 15 reads used up: another EAN gets 429 „nur 15 Abfragen pro Minute“, the listed one 200, also for another person | API | same | `test_a_pick_works_when_the_product_reads_are_used_up` | fails |
| AC-1 | every listed draft is kept; a caller changing its draft doesn't change the kept one | logic | both `test_off.py` | `test_a_product_the_search_listed_is_not_read_again` | fails |
| AC-1 | an unknown EAN is known once a search lists it; a product just read isn't replaced | logic | both `test_off.py` | `test_a_search_replaces_only_an_unknown_product` | fails |
| AC-2 | 15 minutes from the answer; repeating the search doesn't prolong it | logic | both `test_off.py` | `test_a_searchs_products_are_kept_as_long_as_the_search` | guard |
| AC-2 | never searched / too old / cache empty: asked once, 200 | API | `nutrition_tracker/tests/test_api.py` | `test_a_pick_without_the_search_result_asks_once[…]` (3) | guard |
| AC-2 | 404 „Produkt nicht gefunden“, 502 „Open Food Facts nicht erreichbar. Bitte später noch einmal versuchen.“, nothing saved | API | same | `test_a_pick_open_food_facts_can_not_answer` | guard |
| AC-2 | 422 | API | same | `test_unusable_open_food_facts_data_is_refused_not_a_failure` (existing) | guard |
| AC-2 | `name`, `kcal`, `source`, `portions`, `image_url` sent along are ignored, with and without a search | API | same | `test_a_pick_takes_nothing_but_the_ean_from_the_app[…]` (2) | guard |
| AC-3 | held picture, real wait: `POST api/products/off` answers within 3 s, `image: null` | API | same | `test_a_pick_does_not_wait_for_a_slow_picture` | fails |
| AC-3 | the same for `POST api/products` with `image_url`; `PICTURE_WAIT` is 1.5 | API | both `test_product_data.py` | `test_saving_does_not_wait_for_a_slow_picture` | fails |
| AC-3 | picture at once: in the answer (pick) | API | `nutrition_tracker/tests/test_api.py` | `test_a_pick_with_a_quick_picture_has_it_at_once` | guard |
| AC-3 | picture at once and after 0.3 s: in the answer (save) | API | both `test_product_data.py` | `test_a_quick_picture_is_in_the_answer[…]` (2) | guard |
| AC-3, AC-4 | the Essensplaner's save through the link, products in the tracker | API | `nutrition_tracker/tests/test_planner.py` | `test_the_essensplaner_does_not_wait_for_a_slow_picture_either` | fails |
| AC-4 | late picture: `image` and file, asked for once; `wait_for_pictures(0)` is `False` before | API | both `test_product_data.py` | `test_a_late_picture_is_added_to_the_product` | fails |
| AC-4 | entries of two persons and a recipe item get it, those of another product don't; `updated` unchanged, a waiting change with the old `base` is accepted | API | `nutrition_tracker/tests/test_api.py` | `test_a_late_picture_reaches_the_entries_and_recipes_saved_meanwhile` | fails |
| AC-4, AC-5 | product changed meanwhile (without photo): the change stays, the picture is added | API | both `test_product_data.py` | `test_a_product_changed_meanwhile_still_gets_its_late_picture` | fails |
| AC-5 | own photo saved meanwhile stays, `image` and file | API | both `test_product_data.py` | `test_an_own_photo_saved_meanwhile_stays` | fails |
| AC-5 | product deleted meanwhile: no row, no file; nor does the product saved after it get the picture | API | both `test_product_data.py` | `test_a_product_deleted_meanwhile_stays_deleted[…]` (2) | fails |
| AC-5 | its entry keeps its values, without product and picture | API | `nutrition_tracker/tests/test_api.py` | `test_an_entry_of_a_picked_product_deleted_meanwhile_gets_no_picture` | fails |
| AC-5 | late 404, not a JPEG, unreachable: product without picture, can be changed | API | both `test_product_data.py` | `test_a_picture_that_fails_leaves_a_usable_product[…-late]` (3) | fails |
| AC-5 | the same failures at once | API | both `test_product_data.py` | `…[…-at-once]` (3) | guard |
| AC-5 | deadline missed: the wait in the background ends, what comes later is dropped | API | both `test_product_data.py` | `test_a_picture_that_misses_its_deadline_is_left_out` | guard |
| AC-5 | storing fails ("database is locked"): logged, no picture, no file left | API | both `test_product_data.py` | `test_a_late_picture_that_can_not_be_stored_is_logged` | fails |
| AC-6 | „Eintragen“ → result „Vollmilch“: amount form within 3 s with the placeholder „V“, no „Keine Verbindung zu Home Assistant“; „Eintragen“, picture arrives, Übersicht → Tagebuch: the entry has its picture | UI (`-m ui`) | `nutrition_tracker/tests/test_ui.py` | `test_picking_with_a_slow_picture_goes_on_with_the_placeholder` | fails |
| AC-7 | two persons pick the same new EAN at once: same product, one row, one download | API | `nutrition_tracker/tests/test_api.py` | `test_two_picks_at_once_load_the_picture_once` | fails |
| AC-7 | a save refused with 409 „Dieses Produkt ist schon gespeichert: „Quark“.“ downloads nothing | API | both `test_product_data.py` | `test_a_refused_product_loads_no_picture` | fails |

Not applicable: migration and backup (no data change, unless the implementer chooses a migration, see above), German number formats. Offline: a parked barcode uses the same `POST api/products/off`, and its entry gets the picture as in AC-4.

Cases per file (parametrised ones counted): shared `test_off.py` 3 and `test_product_data.py` 17 (each in both add-ons), `nutrition_tracker/tests/test_api.py` 13, `test_planner.py` 1, `test_ui.py` 1. `test_shared.py` checks the new helper by itself (1 more in each suite).

## Existing tests changed

None. Both `conftest.py` import the new fixtures and have the new autouse fixture `no_picture_left`.

## Manual checks

- A slow connection and Open Food Facts out of reach, on a phone: [.tests/ernaehrungstagebuch/04-adding-food.md](../../.tests/ernaehrungstagebuch/04-adding-food.md) NT-ADD-032 (adapted); NT-ADD-017 and [MP-PROD-001](../../.tests/essensplaner/09-products-and-nutrition.md) describe the late picture.
- What the real search answers compared with the product, and whether 1.5 s is enough for most pictures (the analysis' "Measurement"): NT-ADD-033 (new). The stubbed tests can't show either.

## Expected failures before the implementation

```
both, test_off.py
test_a_product_the_search_listed_is_not_read_again          the second product is read again ('Skyr' == 'Quark')
test_a_search_replaces_only_an_unknown_product              the listed product is still unknown (None == draft)

both, test_product_data.py
test_saving_does_not_wait_for_a_slow_picture                Failed: no answer within 3 s: it waited for the picture
test_a_late_picture_is_added_to_the_product                 Failed: no answer within 5 s: it waited for the picture
test_a_product_changed_meanwhile_still_gets_its_late_picture    "
test_an_own_photo_saved_meanwhile_stays                         "
test_a_product_deleted_meanwhile_stays_deleted[2 cases]         "
test_a_picture_that_fails_leaves_a_usable_product[3 late]       "
test_a_late_picture_that_can_not_be_stored_is_logged            "
test_a_refused_product_loads_no_picture                     2 downloads instead of 1

nutrition_tracker, test_api.py
test_a_pick_is_saved_from_the_search_result                 1 product read instead of 0
test_a_pick_works_when_the_product_reads_are_used_up        429 == 200
test_a_pick_does_not_wait_for_a_slow_picture                Failed: no answer within 3 s: it waited for the picture
test_a_late_picture_reaches_the_entries_and_recipes_…       Failed: no answer within 5 s: it waited for the picture
test_an_entry_of_a_picked_product_deleted_meanwhile_…           "
test_two_picks_at_once_load_the_picture_once                2 downloads instead of 1

nutrition_tracker, test_planner.py
test_the_essensplaner_does_not_wait_for_a_slow_picture_either   Failed: no answer within 5 s: it waited for the picture

nutrition_tracker, test_ui.py (-m ui)
test_picking_with_a_slow_picture_goes_on_with_the_placeholder   #fa not visible after 3 s, the row still busy („Lädt …“)
```

Offline suites: Essensplaner 13 failed (all new), 975 passed, 1 skipped (before: 967 passed, 1 skipped); Ernährungstagebuch 20 failed (all new), 552 passed (before: 537 passed). `ruff check .`, `sync_shared.py --check` and `check_test_cases.py`: clean.

UI tests: Ernährungstagebuch, whole suite: 1 failed (the new one), 302 passed. Essensplaner, only `-k "product or scan"`: 12 passed.
