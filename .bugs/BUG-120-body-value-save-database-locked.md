# BUG-120 — Saving a body value can fail with a 500 (`database is locked`) when something else writes at the same moment

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** fixed, unreleased (Ernährungstagebuch)
- **Found:** 2026-12-30, during `/bugfix` (the verifier of BUG-075; 1 of 30 runs of a UI test under load, and on purpose with a pause between read and write)
- **Test cases:** none yet

## What happens
`PUT api/measurements/{kind}/{day}` answers 500 at once, without waiting the 15 s of the database timeout. The phone keeps the change and sends it again at a later sync; it gives up after 5 failed tries. It also makes UI tests fail now and then (see [BUG-114](BUG-114-undo-of-a-move-test-flaky.md)).

## Steps to reproduce
Between the `SELECT` and the `INSERT` of the PUT, let a second connection commit any write.

## Expected
The PUT waits briefly for the other write and then saves.

## Cause
`put_measurement` in `nutrition_tracker/app/routes/body.py` reads and then writes inside a plain `with tx():`. In WAL mode a transaction that has read can't write any more once another connection has committed; SQLite refuses at once.

## Fix idea
`tx(immediate=True)`, as `profiles.py` and `diary.py` do. Test: a second connection writes between the read and the write. `routes/products.py` `update_product` also reads first (`refuse_kcal_gone`); check it, `catalog.py`'s product save and the Essensplaner's plain `tx()` blocks for the same. Release: Ernährungstagebuch patch.
