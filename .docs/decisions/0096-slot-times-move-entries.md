# 0096: Changing the slot times moves the entries that followed them

- **Status:** accepted
- **Date:** 2026-12-28
- **Extends:** the slot rule of [0038](0038-tracker-foundation-and-diary.md) ("slot is stored; without one, it follows from the time"); context: [0041](0041-tracker-offline.md), [0045](0045-data-integrity.md), [0020](0020-screen-redesign.md)

Feature folder: [.features/0005-reslot-entries-on-slot-times](../../.features/0005-reslot-entries-on-slot-times/)

## Context

„Mittag ab“ / „Abend ab“ in the Profil decide the meal of an entry from its time, but only when the entry is saved: the slot is stored with it. A change of the times left every existing entry in its old meal, so an entry at 15:00 saved as Abend stayed in Abend after „Abend ab“ moved to 17:00. The user expected the times to work both ways: a time change moves the entry, and a change of the times moves the entries.

Time and meal often differ on purpose: „+“ under a meal keeps that meal with the current time, a slot can be picked by hand, a bulk move keeps the time, „Gegessen?“ takes the plan's meal. Moving every entry by its time would throw all of these into the wrong meal.

## Decision

- `PUT api/profile` (service `profiles.save_profile`, one `tx(immediate=True)`) re-slots the person's non-deleted entries of **all days** when `noon_from` or `evening_from` change, by this rule: an entry moves when its stored slot is what its time gave under the **old** times and the new times give another slot. An entry whose meal already differed from the old rule counts as put there by hand and stays. No column marks this; each change is judged by the times before it, so an entry whose meal comes to agree with new times follows them from then on.
- The answer carries `moved: [{id, day, from, to}]` (empty when the times didn't change). `GET api/profile` is unchanged.
- A re-slotted entry keeps its `updated` stamp: the slot follows from the rule, and an offline change made on another phone from the entry's earlier state must not be refused with 409 (0045).
- In the Profil, „Speichern“ first sends this phone's waiting changes (`flush()`), so they move with the rest. The phone's copy takes the new slots at once (`store.reslotted`). The snackbar says „Profil gespeichert · N Einträge neu zugeordnet“ with „Rückgängig“, which queues bulk moves back to the old meals (at most 500 ids per call); the new times stay. No question before saving: undo, as everywhere in the app (0020).
- The Profil's hint under „Mahlzeiten“ says so.

The user chose all four points (all days, no new mark, undo instead of asking, flush this phone's queue) at the feature's Gate A.

## Consequences

- No schema change, no migration, no shared file, no Claude call.
- Changes still waiting on another phone keep the meal they were made with when they arrive. Other phones show the new meals when they load the days again.
- Entries for other days got made-up times (08:00 / 12:30 / 19:00, BUG-077). They match the default times, so moving a border past them moves them too; the count in the snackbar and „Rückgängig“ cover that.
- `PUT api/profile` is a full replacement: a client that leaves out the times resets them to 11:00 / 15:00 and now also re-slots entries. The app always sends both.
- The Bericht and the HA sensors don't use the slot, so they are not affected.
