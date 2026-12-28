# 0004: „Eintragen“ shows what was entered recently in any meal, not only recent searches

- **Status:** done
- **Kind:** improvement
- **Requested:** 2026-12-28
- **Branch:** `feature/0004-recently-entered-all-meals`
- **Base commit:** `e8f1e54`
- **QA commit:** `4591271`
- **Decision record:** [0095](../../.docs/decisions/0095-recent-from-other-meals.md)

## Request

From user feedback on 2026-12-28 at commit `5d430ac` (Essensplaner 0.42.6, Ernährungstagebuch 0.15.7).

> Entering: not only recently searched, but also recently entered

German original: „eintragen nicht nur zuletzt gesucht, sondern auch zuletzt eingetragen“

**What the app does today.** With an empty search the add dialog (`nutrition_tracker/app/static/js/views/add.js:162`) shows „Kürzlich eingetragen · <Mahlzeit>“ with a „+“ to enter the same amount again, then „Zuletzt gesucht“. But the entered list holds only entries **of the slot the dialog is for** (`GET api/recent?slot=…`, `routes/favorites.py:65`, `WHERE … AND slot=?`), and it is hidden when picking an ingredient for a recipe (`ctx.pick`, `add.js:165`). So a product eaten at lunch doesn't show when adding to the evening, and when a slot has no entries yet only „Zuletzt gesucht“ shows, which reads as if recent entries were missing.

**Who gains:** people who eat the same things at different meals: fewer searches.

**Related:** 0038 (diary and add dialog), 0041 (offline: the recent list comes from the phone's copy, `cached('recent?slot=…')`), 0075 (Essensplaner recipes in the recent list). Open points for the analysis: one list over all slots or the slot's first and then the others, how many rows, whether recent entries also help when picking an ingredient, how the „+“ (same amount, now, this slot) behaves for an entry from another slot.

## Decisions by the user

2026-12-28, all as the analysis proposed (AC-1 to AC-6 unchanged):

1. Two sections: the meal's own „Kürzlich eingetragen · <Mahlzeit>“ first, then „Kürzlich eingetragen · andere Mahlzeiten“.
2. The other-meals section shows at most 10 rows; the meal's own list stays at 20.
3. When picking an ingredient, recently entered products (both lists) show, without „+“ (AC-5 kept).
4. „+“ on an item from another meal enters it in the dialog's meal, now, with the same amount.

## Log

- 2026-12-28: proposed from user feedback.
- 2026-12-28: analysis started on branch `feature/0004-recently-entered-all-meals` from `main` at `e8f1e54`.
- 2026-12-28: analysed (feature-analyst): go, two sections, 6 acceptance criteria.
- 2026-12-28: approved by the user with the proposed defaults.
- 2026-12-28: tests written (feature-qa), QA commit `4591271`: 11 of 12 new tests fail as planned (the AC-6 old-copy test guards today's behaviour).
- 2026-12-28: tests approved by the user; implementing.
- 2026-12-28: implemented (`4d92e1f`, Ernährungstagebuch 0.17.0 after merging `main` with feature 0003 at 0.16.0); decision 0095; one QA test corrected (see implementation.md).
- 2026-12-28: verified (feature-verifier): passed, AC-1 to AC-6 met.
