# 0005: Changing „Mittag ab“ / „Abend ab“ moves the existing entries to the matching meal

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-28
- **Branch:** `feature/0005-reslot-entries-on-slot-times` (worktree `../home-assistant-addon-meal-0005`)
- **Base commit:** `7a0d394` (rebased; first `e8f1e54`)
- **QA commit:** `6cd160a`
- **Decision record:** [0096](../../.docs/decisions/0096-slot-times-move-entries.md)

## Request

From user feedback on 2026-12-28 at commit `5d430ac` (Essensplaner 0.42.6, Ernährungstagebuch 0.15.7).

First report:

> Entering: choosing Mittag in the dropdown and setting the time manually to evening doesn't change the meal assignment

German original: „eintragen, Auswahl von mittags im dropdown und Uhrzeit manuell auf abends gesetzt, ändert nicht die Mahlzeitordnung“

Clarified by the user the same day:

> I played around a bit with the evening time: it was 15:00 by default, I changed it to 17:00, went back to the entry and could have an evening entry at 15:00. It should be updated vice versa.

**What the app does today.** In the entry form, changing the time sets the meal by the person's slot times (`timeChanged`, `nutrition_tracker/app/static/js/views/entry-form.js:206`, `slotAt` in `format.js:94`); the meal can still be chosen by hand after that. The slot is stored with each entry when it is saved. Changing „Mittag ab“ / „Abend ab“ in the Profil (`views/profile.js:117`, `PUT api/profile`) changes only the rule for later changes: existing entries keep their slot. So an entry saved at 15:00 as Abend (border 15:00) stays in Abend after the border moves to 17:00, although the rule now says Mittag. The user expects the slot times to work both ways: a time change moves the entry, and a change of the slot times moves the entries too.

**Who gains:** anyone adjusting the slot times to their day: the diary, the per-meal sums, the report and the HA sensors (0043) match the new times without re-editing entries.

**Related:** 0038 (diary, slots), 0040 (report), 0041 (offline copy and queue: entries changed on the server must reach the phone's copy), 0043 (sensors per slot). Open points for the analysis: which entries move (all, only from a date on, only today and later), how to keep a slot that was chosen by hand on purpose (it isn't stored today), whether to ask on „Speichern“ in the Profil („N Einträge neu zuordnen?“) or offer undo, and what happens to entries waiting in the offline queue.

## Decisions by the user

- 2026-12-28: existing entries should follow a change of the slot times ("It should be updated vice versa"); the details are open.
- 2026-12-28 (Gate A, approved as analysed):
  - Which entries move: all of the person's days, with „Rückgängig“ in the snackbar.
  - A hand-chosen meal is kept without a new column: an entry whose meal already differed from its time under the old times counts as hand-chosen and never moves.
  - No question before saving: undo after (snackbar „Profil gespeichert · N Einträge neu zugeordnet“).
  - Offline: this phone sends its waiting changes before the profile is saved; changes waiting on another phone keep the meal they were made with.

## Log

- 2026-12-28: proposed from user feedback.
- 2026-12-28: branch created from `main` at `e8f1e54`; analysis started.
- 2026-12-28: analysed (recommendation: go); BUG-077 filed from the analysis.
- 2026-12-28: approved by the user with the proposed defaults.
- 2026-12-28: tests written (`6cd160a`): 10 offline and 4 UI tests, all failing as planned; BUG-076 filed.
- 2026-12-28: tests approved by the user; implementing.
- 2026-12-28: rebased onto `main` (QA commit now `6cd160a`); implemented in `8f6670d` as Ernährungstagebuch 0.18.0, decision 0096; bugs renumbered to BUG-075/076; verifying.
- 2026-12-28: verified (passed, all AC met); done.
- 2026-12-28: `main` (feature 0004, Ernährungstagebuch 0.17.0) merged in; BUG-075 renumbered to BUG-077 (main has its own BUG-075); merged into `main`.
