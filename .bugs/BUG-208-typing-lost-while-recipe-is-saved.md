# BUG-208 — What is typed in the recipe editor while the recipe is being saved is lost

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed, unreleased (Essensplaner)
- **Found:** 2026-12-31, during `/bugfix` (the fixer of BUG-198)
- **Test cases:** none yet

## What happens
Saving can take a while, as Claude sorts in new ingredients. The editor stays usable meanwhile; then the recipe sheet replaces it, and what was typed since the tap on „Speichern“ is gone without a word.

## Steps to reproduce
1. Edit a recipe and add an ingredient that is new (or hold `PUT api/recipes/1`).
2. Tap „Speichern“, then change the title before the answer arrives.

## Expected
The change isn't lost: it stays in the editor, and the person sees that it isn't saved yet.

## Cause
`meal_planner/app/static/js/views/recipe-editor.js`, `on('saveRecipe')`: it reads the form at the tap and calls `showRecipe()` at the end, whatever was typed since.

## Fix idea
Compare the form with what was sent when the answer arrives. If it differs, leave the editor open with a line that says the recipe is saved, but not the changes since. Locking the fields while saving (`inert`) is the simpler way, but a photo picked during the save counts already (BUG-170).
