# 0029: Backup of all recipes as one file

- **Status:** accepted; the file's scope (recipes only, see Consequences) extended by [0065](0065-complete-backups.md)
- **Date:** 2026-12-18

## Context

HA backups include the database, but only as a whole and only for restoring the same installation. Moving recipes to another installation, sharing a collection or keeping an extra copy had no way.

## Decision

- `GET api/backup` downloads `essensplaner-YYYY-MM-DD.json`: `{format: "essensplaner", version: 1, exported, collections, pantry, recipes}`; each recipe with title, servings, collection, source_url, ingredients, steps, tags, rating and its local picture as base64 JPEG (`photo`).
- `POST api/backup` adds the recipes of such a file. It never overwrites: a recipe with the same title (case ignored) and the same normalized link ([0026](0026-background-import.md)) is skipped, so importing a file twice changes nothing. Collections and pantry staples are added. The file is validated like the editor's input (same models); anything else is 422.
- UI: "Sichern und wiederherstellen" under the collections: a download link and a file picker.

## Consequences

- Plans, shopping list and ratings history aren't part of the file (recipes are what is worth moving).
- Files with many photos are large; the restore request gets a two-minute timeout.
