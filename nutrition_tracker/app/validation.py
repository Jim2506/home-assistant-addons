"""Request validation errors in German: FastAPI's own messages are English, so the API answers 422 with the
German labels of the fields that failed ("Ungültige Eingabe: Zutaten 2. Menge").

The same file in both add-ons: tests/test_shared.py fails when the copies differ (decisions 0049, 0084).
"""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def german_detail(errors, labels):
    """The German detail for pydantic's errors; labels: {field name: German label} (models.FIELD_LABELS)."""
    def where(loc):
        parts = [p for p in loc if p not in ("body", "query", "path")]
        return " ".join(f"{p + 1}." if isinstance(p, int) else labels.get(p, str(p)) for p in parts) or "Anfrage"

    return "Ungültige Eingabe: " + ", ".join(dict.fromkeys(where(e["loc"]) for e in errors))


def german_validation_errors(app, labels):
    """Registers the handler on the app."""
    async def german_validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"detail": german_detail(exc.errors(), labels)})

    app.add_exception_handler(RequestValidationError, german_validation_error)
