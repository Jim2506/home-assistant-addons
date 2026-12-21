# 0077: Shopping list: categories sorted in later, items editable, the to-do list in store order; more suggested tags

- **Status:** accepted
- **Date:** 2026-12-22
- **Context of:** [0076](0076-shared-ui-and-recipe-editor.md) (automatic categories in the editor), [0022](0022-todo-sync.md) (to-do sync), [0030](0030-kitchen-batch-2.md) (store order, frequent items)

## Context

The user went shopping with the list and noted:

- Items added by hand all landed under "Sonstiges".
- Amount and unit of an item could not be changed.
- HA's to-do widget on the phone is a plain list, without the app's categories.

How the list is used: it is usually written at home, often the evening before; in the store it should be sorted. One Claude call per item is not needed; the categories may come a few minutes later.

The editor suggested only "vegetarisch" and "schnell"; the user asked for "vegan", "eiweißreich", "leicht", "ofen" and "airfryer".

## Decision

### Categories of items added by hand

- **A known name takes its category at once.** Known: the main category of the name in the recipes, or the category learned for it (`manual_history.category`; a learned one wins). This holds for items added in the app and in HA (Assist, the to-do list).
- **An unknown name waits** (`shopping.category_pending`, the time it was added) and shows under "Noch nicht einsortiert".
- **`categories.sort_in_list`** runs every 30 s:
  - It does nothing while items still come: it waits until none came for two minutes, or the first has waited ten.
  - Then it asks for all waiting names in one call (`categorize`, as for the editor, purpose `categories`, the cheaper model).
  - It counts as one action of the person "list", like shared links. Items added by hand carry no person, and one action per sort-in is negligible.
  - What the model gave is learned for the name. A name that fell back to "Sonstiges" because there was no answer is not learned.
  - The HA to-do list is synced right after.
- **Without an API key nothing waits:** the item is "Sonstiges", as before.

### Changing an item

`PUT api/shopping/item` addresses the row the app shows: a name, all its units.

- **A category goes for the name everywhere:** its rows on the list, `manual_history` (a count of 0 when the name was never added by hand, so it adds no "Häufig" chip) and every recipe's ingredient of that name.
  - Without the recipes, the next rebuild of the list would bring the old category back. A wrong category is a property of the name, not of this one shopping trip.
- **A new quantity makes the row an item by hand with that quantity.**
  - The rows derived from recipes are hidden like cleared ones.
  - If a recipe later asks for more (another recipe, more servings), the derived row comes back with the recipes' amount. This is the existing rule for checked items (`needs_more`), and it is the right hint: "you need more now".
  - Removing the recipe from the list leaves the own item. It is the user's now.
- The app opens a sheet from the quantity (a button, so tapping it doesn't tick the item). Changing needs a connection, like the other changes that rebuild the list.

### The HA to-do list for widgets

- The description holds quantity, variant and **category** ("500 g · light · Milch, Käse & Eier").
- **Open items are kept in store order.**
  - HA reorders to-do items only through its WebSocket API (`todo/item/move` with `uid` and `previous_uid`). After each sync round, `order_moves` compares HA's open items with the wanted order (category in store order, then name; items that aren't ours last) and sends the fewest moves from the top, over one short WebSocket connection (`websockets.sync`, already a dependency for the share listener).
  - A list that answers `not_supported` is left alone for the add-on's run.
  - Done items are not moved; HA shows them apart anyway.
- A widget of the to-do list (the Companion app's to-do widget) thus shows the list sorted, with the category under each item. A custom widget with category headings is not possible with HA's widgets. Store order with the category is the closest.

### More suggested tags

The editor suggests, dashed, until ticked:

- **vegan:** nothing from "Fleisch & Fisch" or "Milch, Käse & Eier", no honey.
- **eiweißreich:** a quarter of the kcal from protein, or 30 g per portion that are at least a fifth. 30 g alone would call a 1200 kcal plate protein-rich.
- **leicht:** at most 500 kcal per portion.
- **ofen:** the steps name Backofen/Ofen, Umluft or Ober-/Unterhitze, or degrees without an air fryer.
- **airfryer:** the steps name an Airfryer or a Heißluftfritteuse.

The suggestions follow the steps, times and nutrition while typing. Ticked tags are kept when the chips are redrawn; before, typing an ingredient name dropped a tag just ticked.

"glutenfrei" and "laktosefrei" are not suggested: from names alone the guess is too often wrong, and a wrong hint there does more harm than none.

## Consequences

- One extra Claude call per shopping trip at most, usually none once the household's names are learned.
- Changing a category on the list changes recipes. This is intended, and the sheet says so for items from recipes.
- The to-do list may be reordered every round if something else reorders it. That is the point of keeping it in store order.
