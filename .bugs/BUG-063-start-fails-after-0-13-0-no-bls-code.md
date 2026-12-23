# BUG-063 — The Ernährungstagebuch doesn't start on an installation that ran 0.12.0 or 0.13.0: „no such column: bls_code“

- **Add-on:** Ernährungstagebuch
- **Severity:** high
- **Status:** fixed in Ernährungstagebuch 0.15.7 (/bugfix, 2026-12-23)
- **Found:** 2026-12-23, in the log of a real installation (the add-on restarts in a loop, every start ends with „Application startup failed“)
- **Test cases:** none yet (closest: tests/test_migrations.py)

## What happens
Every start fails, so the add-on, the diary and the sensors are unreachable:
```
File "/app/app/schema.py", line 131, in init_db
    added, updated = catalog.sync_foods(c)
File "/app/app/catalog.py", line 116, in sync_foods
    picked = "#" not in key and run(c, "SELECT 1 FROM products WHERE bls_code=?", food["bls_code"])
sqlite3.OperationalError: no such column: bls_code
ERROR:    Application startup failed. Exiting.
```
The data is intact; only the start fails.

## Steps to reproduce
1. Start Ernährungstagebuch 0.12.0 or 0.13.0 (published as c8884aa and a3f7530; abc9cee is also marked 0.13.0) on an empty data folder: the database is at `user_version` 6, with the general foods seeded and no `products.bls_code`.
2. Start today's version on that folder: `no such column: bls_code` (reproduced on 2026-12-23 with a 0.13.0 database: v6, 168 products).

## Expected
The add-on starts; the missing column is added by a migration.

## Cause
A released migration step was changed, against the rule in CLAUDE.md („Never change or reorder released migrations“). In 0.12.0 and 0.13.0, step 6 of `MIGRATIONS` was `("products: general foods", lambda c: catalog.seed_foods(c))`, which adds no column. Commit 6463ca2 (0.13.1) replaced it with `("products.bls_code", lambda c: ensure_column(c, "products", "bls_code", "bls_code TEXT"))`, and the comment says the old step was in „0.12.0, which was never released“; 0.13.0 shipped it too. An installation already at v6 never runs the new step 6, and `catalog.sync_foods()` (run by `init_db()` at every start since 0.13.1) queries `bls_code`. `nutrition_tracker/app/schema.py:83`, `nutrition_tracker/app/catalog.py:116`.

## Fix idea
- Append a new step at the end of `MIGRATIONS` (don't touch step 6): `ensure_column(c, "products", "bls_code", "bls_code TEXT")`; it is idempotent, so databases that got it from step 6 are unchanged. Correct the comment on step 6.
- The foods seeded by 0.12.0/0.13.0 (source `generic`, no EAN, no `bls_code`) are then matched by name in `sync_foods` and recorded in `foods_shipped` with `product_id` NULL: they are not added twice, but never get their BLS code nor corrected values. In the same new step (or in `sync_foods`), link a seeded product to its food: same name, `source='generic'`, `ean IS NULL`, `bls_code IS NULL` → set `bls_code` and write `foods_shipped(key, product_id, record)` with the record of what was seeded, so later corrections reach it unless the household edited it.
- Tests in `tests/test_migrations.py`: a database built as 0.13.0 left it (v6, products without `bls_code`, seeded foods) starts, gets the column, adds no duplicate foods, and links the seeded ones.
- Release: Ernährungstagebuch patch. Worth a check by hand that the instance starts and the diary is complete.
