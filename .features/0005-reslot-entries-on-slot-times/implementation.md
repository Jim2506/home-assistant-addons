# Implementation: Changing „Mittag ab“ / „Abend ab“ moves the existing entries to the matching meal

## Commits

- `8f6670d` Feature 0005: changing „Mittag ab“ / „Abend ab“ moves the entries that followed them (Ernährungstagebuch 0.18.0)

## Deviations from the analysis

- **Release numbers.** The analysis expected 0.15.8 → 0.16.0. While this feature was open, feature 0003 was merged into `main` as Ernährungstagebuch 0.16.0 (decision 0094), and the unmerged branch of feature 0004 already claims 0.17.0 and decision 0095. The branch was rebased onto the current `main` (the QA commit is now `6cd160a`), and this feature takes **0.18.0** and decision **0096** so that no two open branches share a number. Whichever branch is merged later may renumber when versions are contiguous.
- **Bug numbers.** The bugs filed by this feature were first BUG-073/074, then BUG-075/076 (the open branch of feature 0006 has a BUG-073). When `main` was merged in before the merge into `main`, it had BUG-073 to BUG-075 of its own, so they are **BUG-077** (default time of other days) and **BUG-076** (stale manual profile scenarios).
- **AC-2 wording** was corrected at the QA step (each change is judged by the times before it), as the user's decision 2 says. No scope change.

## Tests changed after QA

None.

## Notes for the verifier

- Server: `nutrition_tracker/app/profiles.py` `save_profile` (the profile INSERT moved there from `routes/profile.py`; the re-slot runs only when the times changed, inside the same `tx(immediate=True)`; `UPDATE entries SET slot=?` leaves `updated` alone, AC-5). `routes/profile.py` keeps the 400 order check before it, so a refused PUT moves nothing.
- Frontend: `views/profile.js` `saveProfile` awaits `flush()` before the PUT (AC-8), calls `store.reslotted(moved)` (writes the new slots into the phone's server copy, `store.js`), and shows the counted toast with „Rückgängig“ → `moveBack` (queued `entries/bulk` moves per old slot in chunks of 500, effects for the entries on the phone). Nothing moved: the plain „Profil gespeichert“ toast as before.
- `reslotted` does not call `updated()`: the Profil is on screen and its inputs must not be redrawn; the Tagebuch reads the copy when it is opened.
- Docs: decision 0096, `.docs/README.md`, `architecture.md` (`PUT api/profile`), `DOCS.md` (Mahlzeiten), `CHANGELOG.md` 0.18.0. Manual scenarios: `.tests/ernaehrungstagebuch/02-profile-and-goals.md` (NT-GOAL-013, 019–021, written by QA). No backlog item existed.
