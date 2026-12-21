# 0071: A recipe in several collections

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0011](0011-collections.md) (collections, one per recipe), tags as the cross-cutting groups; backlog idea "A recipe in several collections"

## Context

A recipe belonged to exactly one collection. Tags cut across collections, but they are filters inside a collection, not a tile on the start page. A soup that is both "Abends" and "Meal Prep" had to pick one.

## Decision

- **Its own collection stays** (`recipes.collection`): imports go there, the search shows it, the Ernährungstagebuch reads it, and the editor's dropdown sets it as before.
- **`recipes.also_in`** (migration 19) holds the other collections: a JSON list of names, NULL for none, the same storage as the collection name itself.
  - `schema.also_in_json` registers each name and uses its canonical spelling. It keeps every name once and leaves out the recipe's own collection.
  - The API sends `also_in` with every recipe. `POST`/`PUT api/recipes` take it; omitted on `PUT`, it is kept (without a new own collection).
- **The editor** shows "Auch in" under the collection: all other collections as toggle chips. Only when there is more than one collection. A new collection is still made with "+ Neue Sammlung …" and then ticked.
- **The recipe** shows a chip per collection.
- **A collection's view, count and collage** include the recipes that are also in it. `GET api/collections` counts in Python over the recipes (a few hundred), so the join on the name went.
- **Renaming** a collection renames it in `also_in` too.
- **Deleting** a collection:
  - a recipe in other collections too stays there, and the first of them becomes its own;
  - only recipes in this collection alone go to "Unsortiert". `alone` in `GET api/collections` gives their number for the question before deleting.
- **The backup** carries `also_in`.

## Consequences

- No join table: names are what `recipes.collection` stores already, and renames go through the API. A name in `also_in` that is no collection anymore cannot arise through the API.
- The import dialog still picks one collection; more are added in the editor.
