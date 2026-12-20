# 0036: Ingredients in the freezer, marked per plan entry

- **Status:** accepted
- **Date:** 2026-12-20

## Context

- The thaw reminder (0032) takes its ingredients from the categories: everything in "Tiefkühl", and optionally everything in "Fleisch & Fisch". The household sometimes buys meat fresh and sometimes has it frozen. A Bolognese on Friday may use fresh Hackfleisch this week and frozen Hackfleisch next time. So the category alone either reminds too often (always meat) or misses frozen meat.
- Whether something is in the freezer belongs to one planned meal, not to the recipe.
- Something in the freezer is at home, so it shouldn't be bought.

## Decision

- **`plan.thaw`** (migration 14): JSON list of ingredient names of this plan entry that are in the freezer; NULL = none. Only for recipe entries.
- **API:** `PUT api/plan/{id}` takes `thaw` (list of names; omitted keeps, `[]` clears). `GET api/plan` returns `thaw` as a list.
- **Shopping:** marked ingredients are left off this entry's list recipe:
  - by default when the entry goes on the list (check dialog unticks them, "Woche auf die Einkaufsliste" leaves them out);
  - at once when marked while already on the list.
  - Unmarking brings them back, unless they are pantry staples.
- **Sensors:** each meal and each day get the attribute `thaw` (not for leftover days).
- **Blueprint "Ans Auftauen erinnern":** reminds of `thaw` plus "Tiefkühl". The option for all of "Fleisch & Fisch" is now off by default ("Immer an Fleisch und Fisch erinnern"), since marking replaces it. Automations that set the option explicitly keep their value.
- **UI:** the ⋮ menu of a planned recipe lists its ingredients as toggle chips under "Liegt im Tiefkühler" (meat, fish and frozen goods first). The planner card shows the marked ones with a snowflake.
- Copying a week doesn't copy marks: next week's freezer is a different one.

## Consequences

- The reminder names exactly what was put aside, and the list doesn't buy it twice.
- Existing automations created with the old default (meat on) and no explicit value change behaviour after re-importing the blueprint: they no longer remind of unmarked meat. The changelog says so.
