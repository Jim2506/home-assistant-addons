# 0074: The household size as the default servings

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0073](0073-week-filler-choices.md) (servings in "Woche füllen"), [0028](0028-multi-day-planning.md) (planning)

## Context

0073 gave "Woche füllen" a servings field, stored with its other choices. The household (three people) wanted the same number everywhere. Without it, a recipe was shown, planned and bought for whatever it was written for: 4 one day, 2 the next.

## Decision

- **One number on the server:** `settings.household`, read and set through `GET`/`PUT api/household` (`{persons}`, 1–20, null for none). Every phone gets the same value.
- **Where no servings are given, the server takes it.** This covers `POST api/plan`, `POST api/shopping/recipes` without a plan entry, and the fill. The order is the given servings, then the household's, then the recipe's (`household.default_servings`).
- **The frontend loads it once at start** (`js/household.js`, before the first render). It uses it as the default:
  - in the recipe view's servings, so planning, the list and the cooking mode follow from there;
  - in the plan form and its recipe dropdown;
  - on the suggestion cards;
  - in the fill sheet's servings field;
  - for a new recipe typed in.
- **Set in the ⋮ menu of Sammlungen**, as the row "Haushalt" showing "3 Personen" or "Portionen wie im Rezept". It opens a small sheet.
- **"Woche füllen" no longer stores servings.** Its field starts from the household and applies to that fill only. Collections and the slot are still kept (0073).

## Consequences

- The recipe card in a collection still says the recipe's own servings ("4 Portionen"): that is what the recipe yields, not what is planned.
- Existing plan entries and list recipes keep their servings; only new ones start from the household.
- Not in the backup: like the other settings, it belongs to the installation.
