# 0064: What is at home, a week in one tap, swapping a day, sharing the list

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0015](0015-ingredient-names.md) (ingredient names), [0023](0023-ingredient-suggestions.md) (similar names), [0027](0027-check-dialog-pantry.md) (pantry), [0028](0028-multi-day-planning.md) ("Was kochen wir?"), [0063](0063-internals.md) (`name_key`); backlog ideas "Was kann ich damit kochen?", "Plan a whole week in one tap", "Share the shopping list as text"

## Context

The planner helps to plan one meal at a time. Three steps around it were missing:

- **Choosing by what is there:** finding recipes for the zucchini in the fridge meant searching recipe by recipe.
- **A whole week:** an empty week took seven rounds of "Was kochen wir?". Nothing kept the week varied, so pasta could come up three times.
- **Handing the list on:** someone without Home Assistant (a partner shopping on the way home) couldn't get the list.

## Decision

- **No Claude call.** Ingredient names are unified at import (0015). The rules of the ingredients page (`similar.py`: plural, synonyms) are enough to match what is entered. Everything lives in `app/ideas.py`, which also holds the suggestion ranking, moved out of the route.
- **"Was ist da?"** is a field at the top of "Was kochen wir?" (`GET api/plan/with?have=`), not a separate page: it answers the same question.
  - An entered food matches an ingredient when it is the same name, singular or plural, a synonym, a word of it ("Feta" / "Feta light") or the end of a compound ("Tomaten" / "Kirschtomaten").
  - The entered word needs at least four letters to match as the end of a compound, so "Ei" doesn't find "Brei". The start of a compound doesn't count: "Reis" is not "Reisessig".
  - Order: most entered foods used first, then fewest missing ingredients, then the usual ranking.
  - Missing ingredients leave out the pantry staples and the category "Gewürze, Öle & Soßen": they count as at home.
  - Recipes planned this week or cooked recently are not left out: what is in the fridge matters more.
- **"Woche füllen"** (`POST api/plan/fill`) fills every day of the shown week, from today on, that has nothing planned. It takes the suggestions in their order (0028).
  - Variety comes from the **main ingredient** (`ideas.main_key`):
    - meat or fish if the recipe has some;
    - else the item from "Nudeln, Reis & Getreide";
    - else the heaviest dairy or vegetable item. Pieces, cans, packs and bunches get rough weights.
  - Kinds of the same thing count as one: all pasta shapes are "nudeln", and chicken and turkey are "geflügel"; also rice, potatoes and minced meat.
  - A recipe whose main ingredient the week already has is skipped. When nothing fits, the day stays empty rather than repeating: the toast says how many days stayed empty.
  - Undo deletes the new entries.
- **"Anderes Rezept"** in a meal's ⋮ menu (`POST api/plan/{id}/swap`) replaces the recipe with the best suggestion for that week:
  - not one offered before for this entry (the app sends them as `skip`);
  - not repeating a main ingredient of the other days.
  - Servings and day stay. Leftover days get the new recipe. If the entry is on the shopping list, its list recipe changes too, with the new recipe's pantry staples left off, and the list is rebuilt.
  - The menu stays open, so another tap shows the next one.
  - Leftover entries and entries without a recipe can't be swapped.
- **"Liste teilen"** on the shopping list:
  - It sends the unchecked items as plain text, by category in store order: "• Name (note) – quantity".
  - It uses the phone's share sheet (Web Share API; the ingress iframe is same-origin, so no permission is needed), else the clipboard with a toast.
  - It is built from the offline copy, so it works in a dead spot too.

## Consequences

- The main ingredient is a heuristic. A recipe whose ingredients have no categories has none and never blocks another. A small collection can leave days empty instead of repeating.
- "Was ist da?" can miss names the rules don't connect (e.g. "Bergkäse" for "Käse" matches as a compound end, "Käse" for "Gouda" doesn't).
- The shared text is a snapshot; it doesn't update when the list changes.
