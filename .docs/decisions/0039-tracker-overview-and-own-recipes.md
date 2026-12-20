# 0039: Tracker phase 2: week strip, Übersicht, own recipes with sharing

- **Status:** accepted
- **Date:** 2026-12-20
- **Context of:** [0038](0038-tracker-foundation-and-diary.md), phase 2 of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- Phase 2 adds the overview of the day and the week, the week strip, the delta card in the diary, and own recipes that can be shared between the persons of one installation (target picture in nutrition-tracking.md, "Sharing own recipes").
- Diary entries copy values (0038). Recipes have to fit into that without a second way of computing an entry.

## Decision

- **Week:** `GET api/week?day=` returns Monday to Sunday of that day's week with the sums per day, the entry count per day, the week's sums and the day goals. The week goal is 7 × the day goal; the average per day counts only days with entries.
- **Week strip** (shared module `week.js`) on top of Übersicht and Tagebuch, under the day navigation: a ring per day for the share of the kcal goal, red when over, grey (full) on days with entries when there is no goal. Both views show the same chosen day (`state.day`).
- **Übersicht** (new first tab): the day as a gauge plus bars for Fett, Kohlenhydrate and Eiweiß against their goals, and the kcal split by macro (Fett 9 kcal/g, Kohlenhydrate and Eiweiß 4 kcal/g) with sugar; the week as a bar chart with the goal line, a table per day (days to come without difference) and the week's sums. Plain SVG and CSS, colors from HA theme variables (`--warning-color`, `--success-color`, `--info-color` for the macros).
- **Delta card** in the Tagebuch: per nutrient eaten / goal and "noch … g" or "… g zu viel".
- **Own recipes** (`recipes`, `recipe_items`):
  - A recipe belongs to the person who created it (`owner_id`): name, number of portions (`servings`), optionally the weight when done (`total_grams`, else the sum of the items), and items that are product amounts (same units as entries).
  - **Items follow their product**: they store a copy of the product's values (`basis`, name, picture), which is refreshed when the product is changed and kept when it is deleted (`product_id` NULL; the item is kept when the recipe is saved again, referred to by its number). Unlike the diary, a recipe is a template, so corrections of a product should reach it.
  - The API computes totals, values per portion and a **basis like a product's**: values per 100 g and one portion "Portion" of `grams / servings`. An entry of a recipe (`entries.recipe_id`, migration 1) is therefore an ordinary entry with a copied basis, in portions or grams; changing its amount scales the copy, and later changes, unsharing or deleting the recipe don't touch it. Entering a recipe one can no longer see is refused; changing an existing entry of it isn't.
  - Only the creator changes, shares or deletes a recipe (403 with "Nur <Name> kann dieses Rezept ändern."). Others can enter it, add it to their favourites (`recipe_favorites`) and copy it as their own (private, same name; a copy of one's own recipe gets "(Kopie)").
- **Sharing:** private by default. `PUT api/recipes/{id}/sharing` sets everyone in the installation (`shared_all`, includes persons who open the tracker later) or chosen persons (`recipe_shares`, only persons known to the tracker), or private again. Visibility is checked in one SQL condition used by every recipe query. Nothing leaves the installation. `GET api/persons` lists the other persons for the share dialog.
- **Add dialog:** a third tab "Rezepte"; recipes also appear in the search (above products), in the favourites, and in "Kürzlich eingetragen" with "+" (the recent list now groups entries by product or recipe). The recipe editor opens the same dialog in a pick mode (back button, no recipes, no quick entry) to choose an ingredient.
- **Navigation:** Übersicht, Tagebuch, Rezepte, Produkte, Profil. The app still opens on the Tagebuch.

## Consequences

- Recipes hold no pictures and no quick items (a name with kcal) yet; both can be added to `recipe_items`/`recipes` later.
- Phase 3 adds Bericht as a sixth destination; Produkte will then have to move (e.g. into Profil or the Rezepte tab) to keep five tabs.
- Phase 4 (offline) has to keep the visible recipes on the phone; recipe changes stay online-only.
- Phase 5 adds the Essensplaner's recipes to the "Rezepte" tab; they are read-only there, like recipes shared by others.
