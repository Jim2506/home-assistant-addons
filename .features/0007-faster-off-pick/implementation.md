# Implementation: A faster Open Food Facts pick

## Commits

- `0b59b35` Merge main into feature/0007-faster-off-pick (the `/bugfix` run with BUG-152, 219 and 220)
- `4da5727` Feature 0007: an Open Food Facts pick uses the search's answer and doesn't wait for a slow picture (0106)

## Deviations from the analysis

- Product ids are reused in the Essensplaner (BUG-221, a rare case, stays unfixed), which the analysis had wrong. No migration: a new product row ends the wait for an older download of its id (`insert_product_row`).
- The background thread stores a quick picture too; the answer only waits until it is done. There is one way to store a downloaded picture, not two.
- `save_new_product()` in the shared `product_data.py` replaces the same lines in `insert_product`, `save_off_product` and the Essensplaner's `create_product`. `jpeg_of` lost its `until`, which nothing used any more.

## Tests changed after QA

None.

## Notes for the verifier

- `load_picture` and `wait_for_pictures` in `shared/app/product_data.py`, `keep_found` in `shared/app/off.py`, `copies_get_picture` in `nutrition_tracker/app/catalog.py`.
- What belongs to the feature on the current `main`: `git diff main...HEAD`.
