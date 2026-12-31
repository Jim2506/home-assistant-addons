"""Finding the other add-on through the Supervisor (app/link.py, decision 0042). The same module is in
both add-ons; this test is too."""
import threading
import time

import pytest

from app import link


class Reply:
    def __init__(self, status, data=None):
        self.status_code, self.ok, self._data = status, status < 400, data

    def json(self):
        return {"result": "ok" if self.ok else "error", "data": self._data}


def supervisor(addons, asked=None):
    """A fake GET to the Supervisor: addons = {slug or "self": info}."""
    def get(url, headers=None, timeout=None):
        assert headers == {"Authorization": "Bearer t0ken"}
        slug = url.removeprefix("http://supervisor/addons/").removesuffix("/info")
        if asked is not None:
            asked.append(slug)
        return Reply(200, addons[slug]) if slug in addons else Reply(404)
    return get


@pytest.fixture
def partner(monkeypatch):
    monkeypatch.delenv("PARTNER_URL", raising=False)
    monkeypatch.setenv("SUPERVISOR_TOKEN", "t0ken")
    return link.Partner("meal_planner", "nutrition_tracker", 8100, "PARTNER_URL")


ME = {"slug": "5c53de3b_meal_planner", "state": "started", "ip_address": "172.30.33.4"}
OTHER = {"slug": "5c53de3b_nutrition_tracker", "state": "started", "ip_address": "172.30.33.7", "ingress_port": 8100}


def test_a_picture_from_the_other_is_passed_on_only_as_a_jpeg(partner, monkeypatch):
    """Whatever the other answers, only a JPEG reaches the browser (decision 0082)."""
    monkeypatch.setenv("PARTNER_URL", "http://other:8100")
    answers = {"/thumbs/p1.jpg": (200, b"\xff\xd8\xff\xe0 picture"), "/thumbs/p2.jpg": (200, b"<html><script>"),
               "/thumbs/p3.jpg": (404, b"\xff\xd8\xff")}

    class Answer:
        def __init__(self, status, content):
            self.ok, self.content = status < 400, content

    monkeypatch.setattr(link.requests, "request", lambda method, url, **kw: Answer(*answers[url.removeprefix("http://other:8100")]))
    assert partner.picture("p1.jpg") == b"\xff\xd8\xff\xe0 picture"
    assert partner.picture("p2.jpg") is None and partner.picture("p3.jpg") is None
    monkeypatch.delenv("PARTNER_URL")
    monkeypatch.delenv("SUPERVISOR_TOKEN")
    assert partner.picture("p1.jpg") is None  # not there


def test_the_other_add_on_of_the_same_repository_is_found(partner, monkeypatch):
    asked = []
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": OTHER}, asked))
    assert partner.address() == {"url": "http://172.30.33.7:8100", "ip": "172.30.33.7"}
    assert asked == ["self", "5c53de3b_nutrition_tracker"]
    assert partner.available() and partner.address() and len(asked) == 2  # kept for a while


def test_not_installed_or_stopped_means_not_available(partner, monkeypatch):
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME}))
    assert not partner.available()
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": {**OTHER, "state": "stopped"}}))
    assert partner.address(fresh=True) is None


# What the Supervisor answers for an add-on it only knows from its store (GET /addons/<slug>/info).
IN_THE_STORE = {"slug": "5c53de3b_nutrition_tracker", "state": "unknown", "installed": False, "version": None, "version_latest": "0.18.1"}


@pytest.mark.parametrize("info, absent", [
    (IN_THE_STORE, True),
    ({**OTHER, "version": "0.18.1", "state": "stopped"}, False),
    ({**OTHER, "version": "0.18.1", "state": "unknown"}, False),  # installed, its state not known yet
    ({**OTHER, "version": "0.18.1"}, False),  # running
    ({"state": "stopped"}, False),  # no version said: can't tell
])
def test_only_a_clear_answer_means_not_installed(partner, monkeypatch, info, absent):
    """BUG-152: "not installed" and "installed but stopped" are told apart (decision 0104)."""
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": info}))
    assert partner.absent() is absent


def test_an_add_on_the_supervisor_does_not_know_is_not_installed(partner, monkeypatch):
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME}))  # 404 for the other
    assert partner.absent()


def test_without_an_answer_the_other_does_not_count_as_not_installed(partner, monkeypatch):
    """BUG-152: Supervisor not reachable, not ready (400), failing or unreadable: can't tell, so not absent."""
    def down(*a, **k):
        raise link.requests.ConnectionError("refused")

    class Unreadable(Reply):
        def json(self):
            raise ValueError("no JSON")

    def other_answers(reply):
        return lambda url, headers=None, timeout=None: Reply(200, ME) if url.endswith("/self/info") else reply
    for get in (down, supervisor({}), other_answers(Reply(400)), other_answers(Reply(403)), other_answers(Reply(500)),
                other_answers(Unreadable(404)), other_answers(Unreadable(200)), other_answers(Reply(200, None))):
        monkeypatch.setattr(link.requests, "get", get)
        assert not partner.absent() and partner.address() is None


def test_absent_asks_again_instead_of_using_the_last_answer(partner, monkeypatch):
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": IN_THE_STORE}))
    assert partner.absent()
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": {**OTHER, "state": "stopped"}}))
    assert not partner.absent()


def test_a_local_copy_finds_its_local_partner(partner, monkeypatch):
    monkeypatch.setattr(link.requests, "get", supervisor({"self": {**ME, "slug": "local_meal_planner"},
                                                          "local_nutrition_tracker": OTHER}))
    assert partner.available()


def test_calls_are_accepted_only_from_the_partners_ip(partner, monkeypatch):
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": OTHER}))
    assert partner.calls_from("172.30.33.7")
    assert not partner.calls_from("172.30.32.2")  # ingress: the browser, not the other add-on
    # After a restart the partner has a new IP: asked again instead of refusing it for a minute.
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": {**OTHER, "ip_address": "172.30.33.9"}}))
    partner.checked -= link.RECHECK_S
    assert partner.calls_from("172.30.33.9")


def test_unknown_callers_ask_the_supervisor_at_most_every_few_seconds(partner, monkeypatch):
    asked = []
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": OTHER}, asked))
    assert partner.calls_from("172.30.33.7")
    for _ in range(20):
        assert not partner.calls_from("172.30.33.66")
    assert asked == ["self", "5c53de3b_nutrition_tracker"]
    partner.checked -= link.RECHECK_S
    assert not partner.calls_from("172.30.33.66")
    assert len(asked) == 4


def test_inside_home_assistant_only_ingress_and_the_partner_are_admitted(partner, monkeypatch):
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": OTHER}))
    ingress, other, stranger = link.INGRESS_IP, "172.30.33.7", "172.30.33.66"
    for path in ("/", "/api/recipes", "/js/app.js", "/thumbs/1.jpg"):
        assert partner.admits(path, ingress)
        assert not partner.admits(path, stranger)
    assert partner.admits("/thumbs/1.jpg", other)  # pictures for the other add-on
    assert not partner.admits("/api/recipes", other)  # its other calls go to api/link/...
    assert partner.admits("/api/link/eaten", other)
    assert not partner.admits("/api/link/eaten", ingress)


def test_outside_home_assistant_everyone_is_admitted_except_to_links(partner, monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN")
    assert partner.admits("/api/recipes", "127.0.0.1")
    assert not partner.admits("/api/link/eaten", "127.0.0.1")


def test_outside_home_assistant_only_the_variable_links(partner, monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN")
    assert not partner.available() and not partner.calls_from("127.0.0.1")
    assert partner.absent()
    monkeypatch.setenv("PARTNER_URL", "http://localhost:8100/")
    assert partner.address() == {"url": "http://localhost:8100", "ip": None}
    assert partner.calls_from("127.0.0.1") and not partner.absent()


def test_a_call_forwards_the_ha_user_and_fails_softly(partner, monkeypatch):
    monkeypatch.setenv("PARTNER_URL", "http://localhost:8100")
    sent = {}

    class Incoming:
        headers = {"x-remote-user-id": "u-anna", "x-remote-user-display-name": "Anna", "cookie": "secret"}

    def request(method, url, headers=None, timeout=None, **kw):
        sent.update(method=method, url=url, headers=headers, **kw)
        return "reply"

    monkeypatch.setattr(link.requests, "request", request)
    assert partner.call("POST", "/api/link/x", request=Incoming(), json={"a": 1}) == "reply"
    assert sent == {"method": "POST", "url": "http://localhost:8100/api/link/x", "json": {"a": 1},
                    "headers": {"x-remote-user-id": "u-anna", "x-remote-user-display-name": "Anna"}}

    def down(*a, **k):
        raise link.requests.ConnectionError("refused")

    monkeypatch.setattr(link.requests, "request", down)
    with pytest.raises(link.Unavailable):
        partner.call("GET", "/api/link/x")
    monkeypatch.delenv("PARTNER_URL")
    monkeypatch.delenv("SUPERVISOR_TOKEN")
    with pytest.raises(link.Unavailable):
        partner.call("GET", "/api/link/x")


def test_the_watchdog_reaches_the_health_check_from_anywhere(partner, monkeypatch):
    """The Supervisor's watchdog calls /api/health over the internal network, not through ingress (0046)."""
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME}))
    assert partner.admits(link.HEALTH_PATH, "172.30.32.1")
    assert not partner.admits("/api/health/x", "172.30.32.1")


def test_while_one_asks_the_supervisor_the_others_get_the_last_answer(partner, monkeypatch):
    """No caller waits behind another's Supervisor call (review MP-5); only the first answer is awaited."""
    monkeypatch.setattr(link.requests, "get", supervisor({"self": ME, "5c53de3b_nutrition_tracker": OTHER}))
    assert partner.available()
    entered, release = threading.Event(), threading.Event()
    answer = supervisor({"self": ME})  # meanwhile stopped

    def slow(url, headers=None, timeout=None):
        entered.set()
        release.wait(5)
        return answer(url, headers, timeout)
    monkeypatch.setattr(link.requests, "get", slow)
    partner.checked -= link.FOUND_TTL + 1
    asking = threading.Thread(target=partner.address)
    asking.start()
    assert entered.wait(5)
    started = time.monotonic()
    assert partner.address() == {"url": "http://172.30.33.7:8100", "ip": "172.30.33.7"}  # the last answer
    assert time.monotonic() - started < 1
    release.set()
    asking.join(5)
    assert partner.address() is None  # the new answer
