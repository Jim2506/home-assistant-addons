# BUG-009 — A link pasted without https:// is refused with „Ungültige Eingabe: Link“

- **Add-on:** Essensplaner
- **Severity:** low
- **Status:** fixed in Essensplaner 0.42.5 (/bugfix, 2026-12-23)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** MP-IMP-011 (in .tests/essensplaner/01-import.md)

## What happens
Pasting or typing a link such as `www.chefkoch.de/rezepte/…` or `instagram.com/reel/…` (no scheme) into „Rezept hinzufügen“ fails with „Fehlgeschlagen: Ungültige Eingabe: Link“. The message does not say what is wrong, and the add-on could simply add `https://`. Because the refusal is a validation error, it also costs a Claude action (BUG-001).

## Steps to reproduce
1. „Rezept hinzufügen“ → enter `www.chefkoch.de/rezepte/123/x.html` → **Importieren**.

## Expected
The link is completed to `https://www.chefkoch.de/rezepte/123/x.html` and imported. Links with another scheme (`javascript:`) stay refused (`test_an_import_link_must_be_http`), ideally with a clearer message such as „Bitte einen Link mit https:// eingeben.“

## Cause
`meal_planner/app/models.py:30-35` (`http_link`), used by `ImportIn.url` (`models.py:47`):
```python
v = (v or "").strip() or None
if v and urlparse(v).scheme not in ("http", "https"):
    raise ValueError("only http(s) links")
```
`urlparse("www.chefkoch.de/…").scheme` is `""`, so it is refused; the label comes from `FIELD_LABELS["url"] = "Link"` (`models.py:392`). The frontend sends the field as typed (`static/js/views/import.js:66`); the `type="url"` input doesn't block it because no form is submitted.

## Fix idea
In `http_link`, or only for the import (`ImportIn`), prefix `https://` when the value has no scheme and looks like a host (`re.match(r"^[\w-]+(\.[\w-]+)+(/|$)", v)`); keep refusing other schemes. Optionally do the same in `import.js` before sending, so the dialog shows the completed link.
- Tests in `meal_planner/tests/test_api.py`: `{"url": "www.example.com/a"}` imports `https://www.example.com/a` (import stubbed); `javascript:alert(1)` still answers 422.
- Release: patch bump of the Essensplaner with a CHANGELOG entry.
