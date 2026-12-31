"""Body measurements (Gewicht, Hüfte, Taille) and the Bericht: change, BMI, start and target."""
import threading
from datetime import date, timedelta

from app import db
from app.routes import body as body_routes


def ago(n):
    return (date.today() - timedelta(days=n)).isoformat()


def measure(client, kind, day, value):
    r = client.put(f"/api/measurements/{kind}/{day}", json={"value": value})
    assert r.status_code == 200, r.text
    return r.json()


def test_one_value_per_day_and_kind(client):
    measure(client, "weight", ago(0), 82.4)
    measure(client, "weight", ago(0), 82.1)
    measure(client, "waist", ago(0), 90)
    assert db.q("SELECT kind, value FROM measurements ORDER BY kind") == [{"kind": "waist", "value": 90}, {"kind": "weight", "value": 82.1}]


def test_values_are_checked(client):
    r = client.put(f"/api/measurements/weight/{ago(0)}", json={"value": 900})
    assert r.status_code == 400 and r.json()["detail"] == "Gewicht muss zwischen 20 und 400 kg liegen."
    assert client.put(f"/api/measurements/hip/{ago(0)}", json={"value": 10}).status_code == 400
    future = (date.today() + timedelta(days=1)).isoformat()
    assert client.put(f"/api/measurements/weight/{future}", json={"value": 80}).status_code == 400
    assert client.put(f"/api/measurements/arm/{ago(0)}", json={"value": 30}).status_code == 422


def test_report_with_change_bmi_and_progress(client):
    client.put("/api/profile", json={"height_cm": 180, "start_weight": 90, "target_weight": 80})
    for n, v in ((60, 89), (20, 86.5), (10, 85.9), (0, 85)):
        measure(client, "weight", ago(n), v)
    r = client.get("/api/report?kind=weight&days=30").json()
    assert [(x["day"], x["value"], x["change"]) for x in r["values"]] == [(ago(20), 86.5, -2.5), (ago(10), 85.9, -0.6), (ago(0), 85, -0.9)]
    assert r["values"][-1]["bmi"] == 26.2  # 85 / 1.8²
    assert r["latest"] == {"day": ago(0), "value": 85}
    assert (r["start"], r["target"], r["since_start"], r["to_target"], r["progress"], r["bmi"]) == (90, 80, -5, 5, 50, 26.2)
    assert len(client.get("/api/report?kind=weight&days=90").json()["values"]) == 4


def test_report_has_the_last_value_before_the_period(client):
    """BUG-122: with its day, so the phone can lay waiting changes of older days over the report."""
    assert client.get("/api/report?days=30").json()["before"] is None
    for n, v in ((90, 90), (60, 88), (5, 86)):
        measure(client, "weight", ago(n), v)
    assert client.get("/api/report?days=30").json()["before"] == {"day": ago(60), "value": 88}
    assert client.get("/api/report?days=80").json()["before"] == {"day": ago(90), "value": 90}
    assert client.get("/api/report?days=180").json()["before"] is None


def test_start_is_the_first_weight_without_profile(client):
    measure(client, "weight", ago(5), 70)
    measure(client, "weight", ago(1), 71.5)
    r = client.get("/api/report").json()
    assert (r["start"], r["since_start"], r["target"], r["progress"], r["bmi"]) == (70, 1.5, None, None, None)


def test_progress_is_clamped(client):
    client.put("/api/profile", json={"start_weight": 90, "target_weight": 80})
    measure(client, "weight", ago(0), 92)
    assert client.get("/api/report").json()["progress"] == 0
    measure(client, "weight", ago(0), 78)
    assert client.get("/api/report").json()["progress"] == 100


def test_the_bmi_is_rounded_as_the_app_does(client):
    """BUG-150: 61 / 2² = 15.25: the report showed 15.3 while the value waited and 15.2 once it was sent."""
    client.put("/api/profile", json={"height_cm": 200})
    measure(client, "weight", ago(0), 61)
    r = client.get("/api/report?kind=weight&days=30").json()
    assert (r["bmi"], r["values"][0]["bmi"]) == (15.3, 15.3)


def test_progress_is_rounded_as_on_the_phone(client):
    """BUG-156: halves up, as withWaiting in store.js does while the value waits, so sending it doesn't change the number."""
    client.put("/api/profile", json={"start_weight": 80, "target_weight": 70})
    for value, progress in ((78.75, 13), (77.75, 23), (78.76, 12), (76.25, 38)):  # 12.5, 22.5, 12.4 and 37.5 %
        measure(client, "weight", ago(0), value)
        assert client.get("/api/report").json()["progress"] == progress, value


def test_hip_and_waist_have_no_bmi_or_target(client):
    measure(client, "hip", ago(3), 104)
    measure(client, "hip", ago(0), 103)
    r = client.get("/api/report?kind=hip").json()
    assert [x["change"] for x in r["values"]] == [None, -1]
    assert r["values"][0]["bmi"] is None and "target" not in r


def test_delete_and_privacy(client, ben):
    measure(client, "weight", ago(0), 80)
    assert ben.get("/api/report").json()["values"] == []
    ben.delete(f"/api/measurements/weight/{ago(0)}")  # Ben can't delete Anna's
    assert len(client.get("/api/report").json()["values"]) == 1
    client.delete(f"/api/measurements/weight/{ago(0)}")
    assert client.get("/api/report").json()["latest"] is None


def test_move_to_another_day_is_one_change(client):
    """BUG-015: a value moved to another day (from_day) is set there and removed from the old day together."""
    measure(client, "weight", ago(5), 86)
    r = client.put(f"/api/measurements/weight/{ago(3)}", json={"value": 85, "from_day": ago(5)})
    assert r.status_code == 200, r.text
    assert db.q("SELECT day, value FROM measurements") == [{"day": ago(3), "value": 85}]
    measure(client, "weight", ago(3), 84)  # without from_day nothing else changes
    client.put(f"/api/measurements/weight/{ago(3)}", json={"value": 83, "from_day": ago(3)})  # the same day: kept
    assert db.q("SELECT day, value FROM measurements") == [{"day": ago(3), "value": 83}]


def test_a_refused_move_keeps_the_old_day(client):
    """BUG-015: a move whose new value is refused changes nothing, the value stays on its day."""
    measure(client, "weight", ago(5), 86)
    r = client.put(f"/api/measurements/weight/{ago(3)}", json={"value": 500, "from_day": ago(5)})
    assert r.status_code == 400 and r.json()["detail"] == "Gewicht muss zwischen 20 und 400 kg liegen."
    future = (date.today() + timedelta(days=1)).isoformat()
    assert client.put(f"/api/measurements/weight/{future}", json={"value": 85, "from_day": ago(5)}).status_code == 400
    assert db.q("SELECT day, value FROM measurements") == [{"day": ago(5), "value": 86}]


def test_put_answers_the_value_it_replaced(client):
    """BUG-016: the answer has the day's value before the change (was), also for a day outside any shown
    period, so the undo can put it back."""
    assert measure(client, "weight", ago(60), 85)["was"] is None
    assert measure(client, "weight", ago(60), 84.5)["was"] == 85
    measure(client, "weight", ago(5), 86)
    r = client.put(f"/api/measurements/weight/{ago(60)}", json={"value": 86, "from_day": ago(5)})
    assert r.json() == {"kind": "weight", "day": ago(60), "value": 86, "was": 84.5}
    assert measure(client, "waist", ago(60), 90)["was"] is None  # per kind


def test_a_change_sent_again_answers_the_value_before_it(client):
    """BUG-045: the phone sends a change again when its answer was lost; the repeat (the same change id)
    answers what the day had before the first, so the undo puts back the day's real value."""
    measure(client, "weight", ago(5), 86)
    move = {"value": 85, "from_day": ago(5), "change": "c1"}
    assert client.put(f"/api/measurements/weight/{ago(3)}", json=move).json()["was"] is None
    assert client.put(f"/api/measurements/weight/{ago(3)}", json=move).json()["was"] is None  # the repeat
    assert db.q("SELECT day, value FROM measurements") == [{"day": ago(3), "value": 85}]
    save = {"value": 70, "change": "c2"}
    assert client.put(f"/api/measurements/weight/{ago(1)}", json=save).json()["was"] is None
    assert client.put(f"/api/measurements/weight/{ago(1)}", json=save).json()["was"] is None
    # Another change of the same value is a change of its own: it answers the value it replaced.
    assert client.put(f"/api/measurements/weight/{ago(1)}", json={"value": 70, "change": "c3"}).json()["was"] == 70
    assert measure(client, "weight", ago(1), 70)["was"] == 70  # without an id as before


def test_a_value_is_saved_while_something_else_writes(client, monkeypatch):
    """BUG-120: another write between reading the day's value and writing the new one; the save took no write
    lock before reading, so SQLite refused it at once ("database is locked"). One waits for the other, both stay."""
    measure(client, "weight", ago(0), 82)
    q, others = db.q, []

    def read_then_other_write(sql, *a):
        rows = q(sql, *a)
        if sql.startswith("SELECT") and not others:
            others.append(threading.Thread(target=q, args=(
                "INSERT INTO products(name, source, created) VALUES('Anderes', 'manual', ?)", ago(0))))
            others[0].start()
            others[0].join(0.5)  # done by then, unless it has to wait for the save
        return rows
    monkeypatch.setattr(body_routes, "q", read_then_other_write)
    assert measure(client, "weight", ago(0), 81)["was"] == 82
    others[0].join(10)
    assert db.q("SELECT value FROM measurements") == [{"value": 81}]
    assert db.q("SELECT name FROM products") == [{"name": "Anderes"}]
