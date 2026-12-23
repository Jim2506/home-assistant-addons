# BUG-007 — Pasted recipe text has no length limit and goes to Claude uncut

- **Add-on:** Essensplaner
- **Severity:** medium
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** none (MP-IMP area, .tests/essensplaner/01-import.md)

## What happens
The import's „Beschreibungstext“ (`caption`) is sent to Claude as it is, whatever its length; only the request body limit (32 MB) applies. Text read from a web page is cut at 20 000 characters. A very long paste (a whole web page or e-book chapter copied by mistake) makes one expensive call, or one the API refuses as too long, and it still counts as an action. Decision 0050 caps the number of actions, not the cost of one.

## Steps to reproduce
1. In „Rezept hinzufügen“ paste ~500 000 characters of text (no link) → **Importieren**.
2. Look at KI-Nutzung (tokens and cost of the call) or the add-on log.

## Expected
The text is refused with a German message above a sensible limit, or cut like page text (`PAGE_TEXT_LIMIT`).

Actual: everything is sent; a huge input either costs a lot of input tokens or fails with an API error after counting an action.

## Cause
`meal_planner/app/models.py:40-42` (`ImportIn`):
```python
class ImportIn(BaseModel):
    url: str | None = None
    caption: str | None = None
```
No `max_length` (the shared `Text` types and other fields have one; `collection: str` at line 43 is unbounded too). `importer.import_one` (`meal_planner/app/importer.py:820-823`) takes a pasted caption as it is and `importer.py:835` sends `meta["caption"]` to `extract_recipe`. The page fallback is cut: `importer.py:143` `PAGE_TEXT_LIMIT = 20000`, applied at `importer.py:474`. Body cap: `meal_planner/app/guard.py:12` `BODY_MAX = 32 * MB`.

## Fix idea
`caption: Annotated[str, StringConstraints(max_length=…)] | None` in `ImportIn` with a limit comfortably above a long recipe (e.g. 50 000), the validation error translated via `FIELD_LABELS` („Ungültige Eingabe: Text“ is already the label; maybe a clearer German message), plus `collection: Text`. Alternatively cut it in `import_one` like page text. Mirror the limit as `maxlength` on the textarea in `static/js/views/import.js`.
- Tests in `meal_planner/tests/test_api.py`: a caption over the limit answers 422 with the German message and counts no action (with the BUG-001 fix); `tests/test_importer.py` if it is cut instead.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
