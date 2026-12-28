# 0095: „Eintragen“ also lists what was entered at the other meals

- **Status:** accepted
- **Date:** 2026-12-28
- **Feature folder:** [.features/0004-recently-entered-all-meals](../../.features/0004-recently-entered-all-meals/)
- **Amends:** [0038](0038-tracker-foundation-and-diary.md) („Kürzlich eingetragen“ per slot)

## Context

With an empty search the add dialog showed „Kürzlich eingetragen · <Mahlzeit>“: only what the person had entered in the slot the dialog is for (0038: at breakfast the usual breakfast items), then „Zuletzt gesucht“. Something eaten at lunch didn't show when adding to the evening, and a slot without entries showed only „Zuletzt gesucht“, which read as if recent entries were missing. User feedback asked for "not only recently searched, but also recently entered". When picking an ingredient for a recipe, no recent entries showed at all.

## Decision

- **Two sections** (user decision): the slot's own list stays first and unchanged (up to 20). Below it, „Kürzlich eingetragen · andere Mahlzeiten“ lists the products, own recipes and Essensplaner recipes the person entered in the other slots, latest first, each with the amount of its latest entry there, without anything already in the slot's list; at most **10** (user decision). Then „Zuletzt gesucht“. The empty note shows only when every list is empty.
- **API:** `GET api/recent?slot=` answers `{entered, others, searched}`. `others` comes from the same per-item "latest entry" query as `entered` (`slot<>?` instead of `slot=?`), per person, without deleted and quick entries, and through the same visibility check for own recipes (a recipe no longer shared drops out); the items left out make room for the next ones, so the section stays full. Essensplaner recipes come from the entry's copy, without a call to the Essensplaner (0075).
- **„+“** on an item from another meal enters it in the **dialog's** slot, now, with the same amount (user decision), as „+“ does for the slot's own list; toast with „Rückgängig“.
- **Picking an ingredient** (recipe editor): the empty search shows one „Kürzlich eingetragen“ with the products of both lists, without „+“ (user decision); tapping one returns it to the editor.
- **Offline (0041):** the lists come from the phone's copy of `recent?slot=…` as before; a copy saved by an older version has no `others` and is read as an empty list.

## Consequences

- Ernährungstagebuch 0.17.0; no schema change, no shared file, the Essensplaner unchanged.
- The dialog can hold up to 20 + 10 rows of recent items plus „Zuletzt gesucht“; the slot's own items stay at the top.
- Manual checks on a phone: NT-ADD-009, NT-ADD-031 (`.tests/ernaehrungstagebuch/04-adding-food.md`), NT-OFF-008 (`09-offline.md`).
