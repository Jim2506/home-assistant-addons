# Analysis: Changing „Mittag ab“ / „Abend ab“ moves the existing entries to the matching meal

## Need

One person (the slot times are per person, `profiles.noon_from` / `evening_from`, `nutrition_tracker/app/schema.py:13-15`) sets „Mittag ab“ / „Abend ab“ in the Profil to fit their day. Today that changes only the rule for entries saved later: the slot is stored with each entry (`schema.py:23-27`) and `PUT api/profile` writes the profile row and nothing else (`app/routes/profile.py:25-31`). So the diary keeps showing what the user now thinks is the wrong meal. In the user's example, an entry at 15:00 saved as Abend (border 15:00) stays in Abend after the border moves to 17:00. People change these times rarely, usually once or twice after they start using the tracker and then when their routine changes. But a change made today leaves weeks of history out of line, and fixing it means editing each entry by hand or using „Auswählen → Verschieben“ day by day.

What depends on the stored slot: the sums per meal in the Tagebuch (`routes/diary.py:62`, and the phone's copy `static/js/store.js:231`), the meal sections of the Tagebuch, „Kürzlich eingetragen · <Mahlzeit>“ (`routes/favorites.py:73`, `WHERE … slot=?`) and „Von einem anderen Tag kopieren“ per meal (`views/diary.js:254-267`). The request also names the Bericht and the HA sensors. That is not right: neither uses the slot (no `slot` in `report`, `sensor_feed.py` or `ha_sensors.py`; the sensors are day totals, 0043). The feature helps less than the request suggests, but the gain is still real: the diary stays in line with the rule.

What partly covers it today: changing an entry's time sets its meal by the rule (`timeChanged`, `static/js/views/entry-form.js:206`). Bulk „Verschieben“ moves entries to another meal one day at a time (`views/diary.js:163-186`). Nothing re-applies the rule to existing entries.

Earlier decisions: 0038 (`.docs/decisions/0038-tracker-foundation-and-diary.md:23`) says "Slot is stored. Without one, it follows from the time … moving entries keeps their time". That stays true. This feature adds a step that re-applies the rule when the rule changes. Nothing in the backlog or under "Considered and dropped" rules it out.

**The key fact for the design.** Time and slot often disagree on purpose. The add dialog opened from a meal's „+“ keeps that meal with the current time (`views/add.js:37`, `views/diary.js:128`): „+“ under Mittag at 10:30 stores 10:30 / Mittag. „+“ on a recent item does the same (`add.js:305`). A slot picked by hand in the form, a bulk move (`diary.py:158-163` keeps the time) and „Gegessen?“ with the plan's meal (`routes/link.py:49-55`) all give such entries too. Moving every entry by its time would throw all of these into the wrong meal. Only entries that **followed the rule** may follow its change.

## Where it fits

Ernährungstagebuch only. The Essensplaner has meal slots without times, so it has nothing to match. The feature adds no new screen, button or setting: it lives in the existing **Profil → Mahlzeiten** block and its „Speichern“. The undo uses the snackbar the app already uses for every bulk change (`toast(…, {action: 'Rückgängig'})`, 0020/0048, as in `views/diary.js:175-178`).

```
Profil
  Mahlzeiten
  Ein Eintrag landet nach seiner Uhrzeit in einer Mahlzeit; Frühstück beginnt um 0 Uhr.
  Änderst du die Zeiten, wandern deine Einträge mit, außer denen, die du selbst einer
  anderen Mahlzeit zugeordnet hast.
  [Mittag ab 11:00] [Abend ab 17:00]
  [ Speichern ]

  -> Snackbar: „Profil gespeichert · 3 Einträge neu zugeordnet“   [Rückgängig]
     (no entry moved: „Profil gespeichert“ as today)
```

„Rückgängig“ puts the moved entries back into their old meal. The new times stay. After that the entries count as assigned by hand and stay where they are. That also gives the user a way to say "keep my old meals".

## Architecture

**Rule (server, the only place the move happens).** An entry moves when the meal its time gave under the **old** times is its stored slot and the meal its time gives under the **new** times is a different one:

`slot == slot_at(time, old) and slot_at(time, new) != slot` → `slot = slot_at(time, new)`

Entries whose slot already differed from the old rule (picked by hand, a slot's „+“ at another time, moved, „Gegessen?“ with the plan's meal at another time) stay as they are. No new column is needed. Existing entries have no "chosen by hand" mark anyway, and the comparison works the same for old and new entries.

- `app/profiles.py`: new service `save_profile(c, me, b) -> moved`. Inside one `tx(immediate=True)` (0045: read, then write, nothing in between) it reads the old times (`profile_of`, `profiles.py:7-16`), writes the profile (the SQL now in `routes/profile.py:29-31` moves here, per 0084 routes → services), and if `noon_from` or `evening_from` changed it re-slots this person's entries with `deleted=0` by the rule above, using `slot_at` (`profiles.py:31-33`). It returns `[{id, day, from, to}]`.
- `app/routes/profile.py:25-31`: keeps the 400 check, calls the service and answers `profile_answer(me)` plus `"moved": [...]`. `GET api/profile` stays the same.
- The `updated` stamp of a re-slotted entry is **not** changed. Reason: offline changes carry `base` = the `updated` the phone knew (`store.js:315-325`), and the server refuses a change made from an older state with 409 (`diary.py:131-133`). If re-slotting bumped `updated`, an amount edited offline on another phone would be refused and lost because of a slot move the user never made. The slot is derived data, so keeping `updated` means a late edit simply wins, which is what the user did on that phone.
- Frontend `views/profile.js:112-136` (`saveProfile`):
  1. before the PUT, `await flush()` (`store.js:332`, exported), so this phone's queued entries reach the server first and get re-slotted with the rest;
  2. after the answer, a new store function (e.g. `reslotted(moved)` in `store.js`) writes the new slots into the phone's copy of entries by `day`/`id`, so the Tagebuch shows them at once, also offline later;
  3. the toast says how many moved, with „Rückgängig“: per `from` slot, in chunks of at most 500 ids (`BulkIn.ids max_length=500`, `models.py:134`), a queued `POST api/entries/bulk {action: "move", ids, slot: from}` through `change()` with its effects. That is the same as `move()` in `views/diary.js:189-190`; the helper may be lifted next to `saveEntryOf`/`removeEntries` so both use it.
  4. the hint text under „Mahlzeiten“ (`profile.js:35`) gets the sentence from the sketch.
- No change to `format.js` (shared; `slotAt` stays), `entry-form.js`, the link with the Essensplaner (0042; nothing crosses it), HA sensors (they don't use the slot), Claude (no calls, no cost).
- Other phones of the same person pick up the new slots when they reload a week (`loadWeek` → `fetchRange` replaces whole days, `store.js:172-197`) or on `prefetch()` (`store.js:500`). Days on the phone that are not opened again keep the old slots in the copy until they are loaded. That only shows offline, on another phone.

### Data and upgrade

No new table, column or migration, and no `REFERENCES` change. Backup files keep `slot` per entry (`backup.py:154`) and restore inserts entries as they are and the profile only if none exists (`backup.py:116-119`), so a restore re-slots nothing. That is right: nothing was changed by the user. Existing installs see no difference until someone changes „Mittag ab“ / „Abend ab“. The first change then also re-slots entries saved before the update, under the same rule.

## Options considered

1. **Server re-slots, on „Speichern“, the entries that followed the old rule; undo in the snackbar** (chosen). No schema change. Correct for old and new entries. Touches only what the rule had placed. One transaction. Fits the app's "undo instead of asking" (0020, 0048).
2. **Store a "slot chosen by hand" flag per entry** (new column `entries.slot_manual`). It is more exact for new entries, but every client path that sends a slot would have to say whether it was picked or derived (form, „+“ per meal, recent „+“, bulk move, „Gegessen?“, the offline `entryOf`), and existing entries would still need option 1's comparison. More code and a migration for almost the same result.
3. **Ask before saving** („3 Einträge passen zu den neuen Zeiten in eine andere Mahlzeit. Neu zuordnen?“ with `ask()`). This needs a dry-run call or a client-side preview over data the phone may not have (only about 62 days are on the phone). It is also against the app's preference for undo over questions. It stays the alternative in open question 3.
4. **Move all entries strictly by their time.** This breaks every entry added with a meal's „+“ at another time (see the key fact above). Rejected.
5. **Only today and later.** Simpler, but the user's complaint is about a past entry, and the per-meal sums of past days would stay out of line. Offered as open question 1.

Left out on purpose: no setting to switch the behaviour off (undo covers it); deleted entries are not re-slotted (an entry restored later keeps its old slot and then counts as chosen by hand); entries still waiting in **another** phone's queue keep the slot they were made with when they arrive; `defaultTime()` / `SLOT_TIME` (fixed 08:00 / 12:30 / 19:00 for other days) are not adapted to the person's times (filed as a bug, see below); the first report's form behaviour (time → meal) works today and is not changed.

## Acceptance criteria

- **AC-1** With slot times 11:00 / 15:00 and an entry at 15:00 with no slot given (stored `evening`), `PUT api/profile` with `noon_from` "11:00", `evening_from` "17:00" answers 200 with `moved` = `[{id, day, from: "evening", to: "noon"}]`. After that, `GET api/diary` shows the entry with slot `noon` and counts its kcal in `slots.noon`.
- **AC-2** An entry whose stored slot differs from what its time gave under the old times (e.g. 10:30 saved with `slot: "noon"`, and 16:00 saved with `slot: "noon"`) keeps its slot and is not in `moved`. Each change is judged by the times before it: once new times happen to agree with the hand-chosen meal (16:00 as Mittag after „Abend ab“ 17:00), the entry counts as following them and moves with a later change (user decision 2; corrected at the QA step).
- **AC-3** Only the saving person's entries move: Ben's entry at 15:00 (Abend under his own times) is unchanged when Anna changes her times. Deleted entries (`deleted=1`) are not changed and not in `moved`.
- **AC-4** `PUT api/profile` with unchanged slot times (goals or body data changed only) changes no entry and answers `moved: []`.
- **AC-5** A re-slotted entry keeps its `updated` value: a later `PUT api/entries/{id}` with `base` = the `updated` from before the change of times is accepted (200), not refused with 409.
- **AC-6** In the app: Profil → „Abend ab“ 17:00 → „Speichern“ shows the snackbar „Profil gespeichert · 1 Eintrag neu zugeordnet“ (plural „N Einträge neu zugeordnet“, nothing added when none moved). Without a reload the Tagebuch then shows the 15:00 entry under Mittag.
- **AC-7** „Rückgängig“ in that snackbar puts the moved entries back into their old meal (server and Tagebuch); the profile keeps the new times. Saving the same times again moves nothing.
- **AC-8** An entry saved offline on this phone and still waiting in the queue when „Speichern“ is tapped online is on the server before the profile is saved, and is re-slotted like the others.

## Release

- Ernährungstagebuch: 0.15.8 → 0.16.0 (minor; if another feature releases first, the next minor). Essensplaner: no change. Shared files changed: no.
- Docs: a new decision record (next free number, links `.features/0005-reslot-entries-on-slot-times/`, extends 0038's slot rule); `architecture.md` yes (`PUT api/profile` answers `moved`; the re-slot rule next to the `profiles` table); `DOCS.md` yes (the Mahlzeiten paragraph, `nutrition_tracker/DOCS.md:31`); `CHANGELOG.md` entry; manual scenarios in `.tests/ernaehrungstagebuch/02-profile-and-goals.md`; backlog: no item exists.

## Risks

- **Surprising mass moves.** Entries for past days entered through a meal get invented times (`defaultTime`, `entry-form.js:41`: 08:00 / 12:30 / 19:00; `SLOT_TIME`, `planner.py:13`, for „Gegessen?“ on other days). They match the default rule, so moving „Mittag ab“ to 13:00 moves every past lunch entered at 12:30 into Frühstück, which is right by the rule but not what the person ate. Mitigation: the count in the snackbar and one-tap „Rückgängig“. Open question 1 (scope) and the `defaultTime` bug below reduce this further.
- **Data loss:** none. Only `slot` changes, `updated` stays (AC-5), so no offline edit is refused because of it. The undo uses the existing queued bulk move.
- **Privacy:** only `person_id = me` rows (AC-3); the answer lists only the person's own ids.
- **Performance:** one SELECT of the person's non-deleted entries and an `executemany` UPDATE in one transaction; years of entries (~10,000 rows) take well under a second. The `moved` answer is ~60 bytes per entry. The phone loops over `moved` once.
- **Security (0044, 0085):** no new input. The times are already validated (`ClockTime`, `models.py:35`; order check `routes/profile.py:27`).
- **Partial PUT:** `ProfileIn` defaults the times to 11:00 / 15:00 (`models.py:61-62`). A client sending only goals would reset the times and now also re-slot entries. The app always sends both times (`profile.js:117`); the API docs should say the PUT is a full replacement.

## Open questions

1. **Which entries move: all days, or only from some day on?** Proposed default: all of the person's entries (every day), under the rule above. History stays consistent and the snackbar's undo is there.
2. **How to keep a meal that was chosen by hand?** Proposed default: no new mark. An entry counts as chosen by hand when its meal already differed from what its time gave under the old times. Those, and entries recorded with „Gegessen?“ whose meal came from the plan at another time, never move. Entries that matched the old rule move, also when they matched by chance.
3. **Ask before, or undo after?** Proposed default: undo. „Profil gespeichert · N Einträge neu zugeordnet“ with „Rückgängig“ (the app's rule, 0020/0048). Asking would need a preview call and an extra tap.
4. **Offline queue:** proposed default: this phone sends its waiting changes before saving the profile (the profile can only be saved online anyway). Changes still waiting on another phone keep the meal they were made with when they arrive later.

## Recommendation

**go**: the feature is small and fits where it should, with no schema change, no shared file and no new UI place. It covers what the user asked for: the slot times work both ways. Moving only the entries that followed the old rule is the important design point; without it the change would scramble every entry added with a meal's „+“. Keeping `updated` keeps the offline guarantees of 0041/0045. The four defaults above should be confirmed by the user before the QA step, question 1 most of all.
