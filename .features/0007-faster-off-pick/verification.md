# Verification: A faster Open Food Facts pick

**Result: passed** (2026-12-31, at `fe10f2f`)

## Acceptance criteria

`off.py` and `product_data.py` are the shared files (`shared/app/`).

| AC | Result | Tests (all pass) | Code |
|---|---|---|---|
| AC-1 | met | `test_a_pick_is_saved_from_the_search_result`, `test_a_pick_works_when_the_product_reads_are_used_up`, `test_a_product_the_search_listed_is_not_read_again`, `test_a_search_replaces_only_an_unknown_product` | `off.py:101` (`keep_found`), called at `:222`; `cached` answers from the kept draft before it counts a request |
| AC-2 | met | `test_a_pick_without_the_search_result_asks_once[3 cases]`, `test_a_pick_open_food_facts_can_not_answer`, `test_unusable_open_food_facts_data_is_refused_not_a_failure`, `test_a_pick_takes_nothing_but_the_ean_from_the_app[2]`, `test_a_searchs_products_are_kept_as_long_as_the_search` | `nutrition_tracker/app/routes/products.py:76` (errors unchanged, only `b.ean` is used), `off.py:195` |
| AC-3 | met | `test_a_pick_does_not_wait_for_a_slow_picture`, `test_saving_does_not_wait_for_a_slow_picture` (both), `test_a_quick_picture_is_in_the_answer[2]` (both), `test_a_pick_with_a_quick_picture_has_it_at_once`, `test_the_essensplaner_does_not_wait_for_a_slow_picture_either` | `product_data.py:32`, `:137`, `:167`, `:252`; `meal_planner/app/routes/products.py:115`; `nutrition_tracker/app/catalog.py:135` |
| AC-4 | met | `test_a_late_picture_is_added_to_the_product` (both), `test_a_late_picture_reaches_the_entries_and_recipes_saved_meanwhile`, `test_a_product_changed_meanwhile_still_gets_its_late_picture` (both) | `product_data.py:149-156`; `nutrition_tracker/app/catalog.py:139` (`updated` isn't written) |
| AC-5 | met | `test_an_own_photo_saved_meanwhile_stays`, `test_a_product_deleted_meanwhile_stays_deleted[2]`, `test_a_picture_that_fails_leaves_a_usable_product[6]`, `test_a_picture_that_misses_its_deadline_is_left_out`, `test_a_late_picture_that_can_not_be_stored_is_logged` (all both), `test_an_entry_of_a_picked_product_deleted_meanwhile_gets_no_picture` | `product_data.py:153` (product exists, has no picture, and this is the download it waits for, in one write transaction), `:235` (a reused id ends the wait) |
| AC-6 | met | `test_picking_with_a_slow_picture_goes_on_with_the_placeholder` (`-m ui`) | no frontend change needed; the answer of `POST api/products/off` has `image: null`, `productThumb` shows the letter |
| AC-7 | met | `test_two_picks_at_once_load_the_picture_once`, `test_two_saves_of_one_open_food_facts_product_at_once_get_the_same_product`, `test_a_refused_product_loads_no_picture` (both) | `product_data.py:256-261`: checked and inserted in one `tx(immediate=True)`; only the request that inserted downloads |

The tests notice when the code is wrong. In a throwaway copy, five parts were taken out one at a time, and each time the matching tests failed: the end of the wait for a reused id, the "no picture yet" check, the copies to entries and recipe items, not replacing a product read lately, keeping the search's drafts.

## Tests since QA

Unchanged. The feature's test changes against `e94467e` are line for line those of the QA commit against its parent state. What else differs since `dfe81c3` (`test_link.py`, `test_tracker.py`, the Essensplaner's `test_ui.py`) is exactly what `main` brought. No existing test lost a line.

## Runs

```
meal_planner:       pytest -q        1029 passed, 1 skipped, 431 deselected in 63.97s
                    pytest -q -m ui  139 + 139 + 140 = 418 passed (three parts at once, all 418 collected)
nutrition_tracker:  pytest -q        580 passed, 309 deselected in 52.98s
                    pytest -q -m ui  101 + 101 + 101 = 303 passed (three parts at once, all 303 collected)
root:               ruff check .     All checks passed!
                    python tools/sync_shared.py --check  30 shared files, the same in both add-ons
                    python tools/check_test_cases.py     654 test cases in 28 files, as .tests/README.md says
```

No test had to be repeated.

## Release checklist

- [x] `Changelog-Feature(nutrition_tracker)` and `Changelog-Feature(meal_planner)` in `4da5727`, true and for users; `version` and `CHANGELOG.md` untouched. Two lines instead of one for `both`, because the search exists only in the Ernährungstagebuch
- [x] Shared files edited in `shared/` and synced
- [x] Migration: none, no schema change
- [x] German texts: no new ones, no new request field or option
- [x] Frontend conventions: no frontend change
- [x] Decision record [0106](../../.docs/decisions/0106-a-faster-open-food-facts-pick.md) linked in `.docs/README.md`, links this folder; `architecture.md` updated; no backlog item; `DOCS.md` not needed

## Beyond the criteria

- `save_new_product()` replaces the same lines in three places, and `jpeg_of` lost its unused `until`. Both are in `implementation.md`, and nothing else depended on them.
- "Where it fits" holds: no new screen, text or setting; the placeholder is the usual one.
- Security: no new route or input. Pictures keep the host, redirect, size and JPEG checks. The late picture is written to entries of all persons who entered the product, as deleting a product does; nobody sees another person's data through it.

Remark, doesn't block:

- Not checked here, because nothing may call the real Open Food Facts: whether its search answers pictures and portions as fully as a product read, and whether 1.5 s is enough for most pictures. NT-ADD-033 checks both by hand. If the search often leaves the picture out, a picked product stays without one, where it had one before.

## To fix

Nothing.
