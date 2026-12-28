# 0004: „Eintragen“ shows what was entered recently in any meal, not only recent searches

- **Status:** analysed
- **Kind:** improvement
- **Requested:** 2026-12-28
- **Branch:** `feature/0004-recently-entered-all-meals`
- **Base commit:** `e8f1e54`
- **QA commit:** (not yet)
- **Decision record:** (not yet)

## Request

From user feedback on 2026-12-28 at commit `5d430ac` (Essensplaner 0.42.6, Ernährungstagebuch 0.15.7).

> Entering: not only recently searched, but also recently entered

German original: „eintragen nicht nur zuletzt gesucht, sondern auch zuletzt eingetragen“

**What the app does today.** With an empty search the add dialog (`nutrition_tracker/app/static/js/views/add.js:162`) shows „Kürzlich eingetragen · <Mahlzeit>“ with a „+“ to enter the same amount again, then „Zuletzt gesucht“. But the entered list holds only entries **of the slot the dialog is for** (`GET api/recent?slot=…`, `routes/favorites.py:65`, `WHERE … AND slot=?`), and it is hidden when picking an ingredient for a recipe (`ctx.pick`, `add.js:165`). So a product eaten at lunch doesn't show when adding to the evening, and when a slot has no entries yet only „Zuletzt gesucht“ shows, which reads as if recent entries were missing.

**Who gains:** people who eat the same things at different meals: fewer searches.

**Related:** 0038 (diary and add dialog), 0041 (offline: the recent list comes from the phone's copy, `cached('recent?slot=…')`), 0075 (Essensplaner recipes in the recent list). Open points for the analysis: one list over all slots or the slot's first and then the others, how many rows, whether recent entries also help when picking an ingredient, how the „+“ (same amount, now, this slot) behaves for an entry from another slot.

## Decisions by the user

(none yet)

## Log

- 2026-12-28: proposed from user feedback.
- 2026-12-28: analysis started on branch `feature/0004-recently-entered-all-meals` from `main` at `e8f1e54`.
- 2026-12-28: analysed (feature-analyst): go, two sections, 6 acceptance criteria.
