"""Size limits and security headers on every request (app/guard.py, decision 0082). The same module is in
both add-ons; this test is too."""
from app import guard, main
from app.routes import backup

JSON = {"content-type": "application/json"}
TOO_BIG = guard.BODY_MAX + 1


def test_every_answer_carries_the_security_headers(client):
    for path in ("/", "/js/app.js", "/api/health", "/api/nothing-here"):
        r = client.get(path)
        assert r.headers["content-security-policy"] == guard.CSP, path
        assert r.headers["x-content-type-options"] == "nosniff", path
    assert "script-src 'self';" in guard.CSP and "unsafe-eval" not in guard.CSP


def test_a_body_over_the_limit_is_refused_before_it_is_read(client):
    r = client.post("/api/recipes", content=b" " * TOO_BIG, headers=JSON)
    assert r.status_code == 413  # plain text from the framework, outside our middlewares; api.js says it in German


def test_a_body_without_length_is_counted(client):
    def chunks():
        for _ in range(TOO_BIG // guard.MB + 1):
            yield b" " * guard.MB

    assert client.post("/api/recipes", content=chunks(), headers=JSON).status_code == 413


def test_a_restore_may_be_bigger():
    limits = {(r.path, m): r.max_body_size for r in backup.router.routes for m in r.methods if r.max_body_size}
    assert limits == {("/api/backup", "POST"): guard.RESTORE_MAX}
    assert main.app.max_body_size == guard.BODY_MAX
