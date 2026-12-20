# 0045: Data integrity: no doubles, no reused ids, stale offline changes refused

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0025](0025-versioned-migrations.md) (migrations), [0041](0041-tracker-offline.md) (the tracker's offline queue), [0042](0042-tracker-essensplaner-link.md) ("Gegessen?" and product links between the add-ons), [0043](0043-tracker-ha-sensors.md) (sensors), [0044](0044-security-boundaries.md) (the review this comes from)

## Context

The review of 2026-12-20 found ways to get wrong data without anyone doing anything wrong:

- **Check, then insert** in two steps: a double tap on "Gegessen?", or the Essensplaner retrying after a timeout, could record a meal twice. The same for putting a plan entry on the shopping list, creating a collection, or switching the sensors on (a 500 then).
- **Reused ids:** without `AUTOINCREMENT`, SQLite gives the id of the deleted newest row to the next one. A deleted plan entry's id then belongs to a new one, which the Ernährungstagebuch shows as "eaten"; the same for the Essensplaner's recipes (in the tracker's entries) and the tracker's products (linked by the Essensplaner).
- **Stale offline changes:** the tracker's queue (0041) sent a change made offline as it was. If the entry had been changed or deleted on another device meanwhile, the old change overwrote it or brought it back.
- **Merging ingredients** moved only the links to own products. Pantry staples, ingredients unticked for a recipe on the list, freezer marks of plan entries and the links to the tracker's products kept the old name, so a merged ingredient came back on the shopping list.

## Decision

- **Write lock first where a check decides:** `tx(immediate=True)` starts the transaction with `BEGIN IMMEDIATE`, so nothing can change between the check and the write. Used for "Gegessen?", the change and bulk endpoints of entries, switching the sensors, changing an own recipe (it may have been deleted meanwhile), putting a plan entry on the list and creating a collection.
- **One entry per plan entry and person:** a partial unique index `entries(person_id, plan_id) WHERE deleted=0 AND plan_id IS NOT NULL` (tracker migration 3; doubles already there are marked deleted, the first kept). Bringing back a deleted "eaten" entry (undo) is skipped when the meal was recorded again meanwhile; a single change that would do it gets 409.
- **Ids are never given twice:** migrations rebuild the tables with `INTEGER PRIMARY KEY AUTOINCREMENT` (Essensplaner migration 15: `plan`, `recipes`; tracker migration 4: `products`, `recipes`). `autoincrement()` copies the rows with their ids, keeps columns, constraints and indexes, and starts the sequence at the highest id. An id reused before the migration stays as it is.
- **Stale offline changes are refused:** an entry's `updated` is now to the microsecond and always later than the one before. When the app sends a change of an entry, it adds `base`, the `updated` of its copy of the entry from the server (taken when it is sent, so several changes in the queue go one after the other). If the entry has another `updated`, the server answers 409 "Der Eintrag wurde inzwischen auf einem anderen Gerät geändert." (or "gelöscht."). The app shows "Nicht gespeichert: …", drops the change and loads the day again. The same change sent twice (its answer got lost) is accepted without change. Without `base` (a new entry, an undo, older app versions) a change is saved as before. After a change, the app keeps the entry as the server answered it (with its new `updated`); the bulk restore now answers with the entries it brought back.
- **Merging keeps what was left off:** the target takes over the pantry mark, the names in `shopping_recipes.excluded` and `plan.thaw`, and the link to a tracker product (if it has none).
- **Not done:** WAL mode. It mostly helps readers while someone writes, which this household-sized load doesn't need, and it changes how HA's backup of a live database behaves (the review's HA-3); decided together with the backup mode. No foreign keys on the existing tables (they would need more table rebuilds).

## Consequences

- A change made offline on one phone loses against a newer one from another phone; the user sees the message and does it again if still wanted.
- Entries' `updated` has two formats in old rows (seconds) and new ones (microseconds); it is only compared for equality.
- Migrations copy the `plan`, `recipes` and `products` tables once, with a backup first (0025).
