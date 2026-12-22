"""Request size limits and security headers (decision 0082). The same file in both add-ons.

Behind ingress the pages run on Home Assistant's own origin, so script that got in would act with the
viewer's HA session. The Content-Security-Policy lets only our own files run (the apps have no inline
scripts or handlers); nosniff stops a browser from reading a picture or a JSON answer as a page.

FastAPI reads a whole JSON body into memory before it validates it, and uvicorn has no limit of its
own: the app's max_body_size (BODY_MAX) caps every body, counted while it arrives, with a 413; the
restore route allows RESTORE_MAX. The frontend shows the 413 in German (api.js).
"""
MB = 1024 * 1024
BODY_MAX = 32 * MB  # a recipe or product with its photo, an import with up to four pictures
RESTORE_MAX = 256 * MB  # POST api/backup: a whole backup with its pictures
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob: https://*.openfoodfacts.org; media-src 'self'; connect-src 'self'; "
       "object-src 'none'; base-uri 'self'; form-action 'self'")
HEADERS = [(b"content-security-policy", CSP.encode()), (b"x-content-type-options", b"nosniff")]


class SecurityHeaders:
    """ASGI middleware: the headers above on every response."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                names = {k.lower() for k, _ in message.get("headers", [])}
                message["headers"] = [*message.get("headers", []), *(h for h in HEADERS if h[0] not in names)]
            await send(message)

        await self.app(scope, receive, send_with_headers)
