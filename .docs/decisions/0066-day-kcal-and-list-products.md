# 0066: Planned kcal per day, the linked product on the shopping list

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0034](0034-products-and-ingredient-nutrition.md) (products and recipe nutrition), [0042](0042-tracker-essensplaner-link.md) (products in the Ernährungstagebuch); [nutrition-tracking.md](../nutrition-tracking.md) ("Later: the planner's day total and the linked product on the shopping list"); backlog ideas 9 and 10

## Context

Recipes know their kcal per portion (0034), and ingredients are linked to the products the household buys. Two places didn't use that yet:

- **The planner:** someone keeping to a goal in the Ernährungstagebuch couldn't see what a planned day adds up to.
- **The shopping list:** a linked product ("Frischkäse" → "Exquisa Frischkäse light") only showed in the recipe. Whoever shops had to know which one is meant.

## Decision

- **Day total in the planner.**
  - `GET api/plan` gives each entry `kcal`: one portion of its recipe, the same value the recipe shows (`nutrition.with_nutrition`). It is computed in the route; `plan_entries` stays without it, since the HA sensors don't need it.
  - The day header adds up one portion of each meal, as one person eats it. Leftover days count, since they are eaten too.
  - The text is rounded to tens: "ca. 1.850 kcal". If a meal has no values (an entry without recipe, a recipe without nutrition), it says "mind. 640 kcal". A day without any values shows nothing.
  - It shows whether the Ernährungstagebuch is installed or not: recipe nutrition is the Essensplaner's own. A small grey line takes little room, and a title explains "pro Person".
  - Only kcal: macros would crowd the header, and the recipe has them.
- **The linked product on the shopping list.**
  - `GET api/shopping` gives each item `product` (`{id, name, brand, image}` or null). It is the product linked to the ingredient's name (`nutrition.linked_products`, by `name_key`). The products are the Essensplaner's own, or the Ernährungstagebuch's after the move (0042), from the cache the recipes use.
  - An item added by hand gets the product too, if its name is linked.
  - It shows under the item name like in the recipe: the product icon with brand and name, no picture. The row stays one tap target, and a picture per row would make the list long.
  - The shared text adds it after the amount: "• Frischkäse – 200 g · Exquisa Frischkäse light".
  - When the Ernährungstagebuch is stopped, the list loads as before, without products.
- `nutrition.known_values` is split: `linked_products()` alone for the list, which doesn't need the estimates; `product_label()` gives the same four fields in the recipe and on the list.

## Consequences

- The planner shows what a day amounts to without opening each recipe. It is a planning value: what is really eaten goes into the diary with "Gegessen?".
- A list item names the exact product to buy, also in the text sent to someone without Home Assistant.
- The HA to-do list (`todo_sync`) still has names only.
- Loading the plan reads the recipes of the shown fortnight once more. Through the tracker, the products come from the cache (30 seconds).
