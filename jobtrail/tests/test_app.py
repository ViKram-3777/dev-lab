from datetime import date, timedelta

import pytest

from app import create_app
from app.api import apply_status_rules


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": str(tmp_path / "t.sqlite")})


@pytest.fixture
def client(app):
    return app.test_client()


def token(client):
    client.get("/login")
    with client.session_transaction() as sess:
        return sess["csrf"]


def register(client, username="alice", password="password1"):
    return client.post("/register", data={"username": username, "password": password,
                                          "confirm": password, "csrf_token": token(client)})


def call(client, method, url, payload=None):
    return getattr(client, method)(url, json=payload, headers={"X-CSRF-Token": token(client)})


def job(**overrides):
    data = {"company": "Acme", "role": "Backend Intern", "status": "wishlist", "priority": "high",
            "location": "Pune", "job_url": "https://acme.example/jobs/1", "salary": "6 LPA", "notes": "Referral"}
    data.update(overrides)
    return data


def create(client, **overrides):
    response = call(client, "post", "/api/applications", job(**overrides))
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def column(client, status):
    rows = client.get("/api/applications").get_json()["applications"]
    return [r["company"] for r in sorted(rows, key=lambda r: r["position"]) if r["status"] == status]


def test_requires_login_and_csrf(client):
    assert client.get("/board").status_code == 302
    assert client.get("/api/applications").status_code == 401
    register(client)
    assert client.post("/api/applications", json=job()).status_code == 400


def test_auth_validation_and_login(client):
    assert b"at least 8 characters" in client.post("/register", data={
        "username": "bob", "password": "short", "confirm": "short", "csrf_token": token(client)}).data
    assert register(client).status_code == 302
    client.post("/logout", data={"csrf_token": token(client)})
    assert b"Incorrect" in client.post("/login", data={"username": "alice", "password": "x", "csrf_token": token(client)}).data
    assert client.post("/login", data={"username": "alice", "password": "password1", "csrf_token": token(client)}).status_code == 302


@pytest.mark.parametrize("bad", [
    {"company": ""}, {"role": "   "}, {"company": "x" * 81}, {"status": "ghosted"}, {"priority": "urgent"},
    {"job_url": "javascript:alert(1)"}, {"job_url": "ftp://x.com"}, {"applied_date": "2026-13-40"},
    {"follow_up_date": "tomorrow"}, {"notes": "n" * 2001},
])
def test_validation_rejects_bad_input(client, bad):
    register(client)
    response = call(client, "post", "/api/applications", job(**bad))
    assert response.status_code == 422 and response.get_json()["fields"]


def test_crud_and_history(client):
    register(client)
    created = create(client)
    assert created["status"] == "wishlist" and created["applied_date"] is None
    updated = call(client, "put", f"/api/applications/{created['id']}", job(status="applied", company="Acme Corp"))
    body = updated.get_json()
    assert body["company"] == "Acme Corp" and body["applied_date"] == date.today().isoformat()
    detail = client.get(f"/api/applications/{created['id']}").get_json()
    assert [h["to_status"] for h in detail["history"]] == ["wishlist", "applied"]
    assert call(client, "delete", f"/api/applications/{created['id']}").status_code == 204
    assert call(client, "delete", f"/api/applications/{created['id']}").status_code == 404


def test_status_rules():
    today = date(2026, 12, 3)
    values = {"applied_date": None, "follow_up_date": None}
    apply_status_rules(values, "applied", today)
    assert values == {"applied_date": "2026-12-03", "follow_up_date": (today + timedelta(days=7)).isoformat()}
    kept = {"applied_date": "2026-11-01", "follow_up_date": "2026-12-20"}
    apply_status_rules(kept, "applied", today)
    assert kept == {"applied_date": "2026-11-01", "follow_up_date": "2026-12-20"}  # user choices win
    apply_status_rules(kept, "rejected", today)
    assert kept["follow_up_date"] is None


def test_move_reorders_within_and_across_columns(client):
    register(client)
    a, b, c = (create(client, company=name) for name in "ABC")
    assert column(client, "wishlist") == ["A", "B", "C"]
    call(client, "post", f"/api/applications/{c['id']}/move", {"status": "wishlist", "index": 0})
    assert column(client, "wishlist") == ["C", "A", "B"]
    moved = call(client, "post", f"/api/applications/{a['id']}/move", {"status": "applied", "index": 0}).get_json()
    assert [x["company"] for x in moved["applications"]] == ["A"]
    assert moved["applications"][0]["follow_up_date"] is not None  # reminder auto-scheduled
    assert column(client, "wishlist") == ["C", "B"]
    call(client, "post", f"/api/applications/{b['id']}/move", {"status": "applied", "index": 999})
    assert column(client, "applied") == ["A", "B"]  # out-of-range index is clamped to the end


def test_move_validation(client):
    register(client)
    app_id = create(client)["id"]
    for payload in ({"status": "nope", "index": 0}, {"status": "applied", "index": "0"},
                    {"status": "applied", "index": True}, {"status": "applied"}):
        assert call(client, "post", f"/api/applications/{app_id}/move", payload).status_code == 422
    assert call(client, "post", "/api/applications/9999/move", {"status": "applied", "index": 0}).status_code == 404


def test_stats_funnel_uses_history(client):
    register(client)
    x = create(client, company="X", status="applied")
    y = create(client, company="Y", status="applied")
    create(client, company="Z", status="wishlist")
    for status in ("interview", "offer"):
        call(client, "post", f"/api/applications/{x['id']}/move", {"status": status, "index": 0})
    call(client, "post", f"/api/applications/{y['id']}/move", {"status": "rejected", "index": 0})
    stats = client.get("/api/stats").get_json()
    assert stats["total"] == 3 and stats["counts"]["offer"] == 1 and stats["counts"]["rejected"] == 1
    assert stats["funnel"] == {"applied": 2, "interview": 1, "offer": 1}  # rejected Y still counts as applied
    assert stats["interview_rate"] == 50.0 and stats["offer_rate"] == 50.0
    assert len(stats["weekly"]) == 8 and stats["weekly"][-1]["count"] == 2


def test_stats_empty_account(client):
    register(client)
    stats = client.get("/api/stats").get_json()
    assert stats["total"] == 0 and stats["interview_rate"] is None


def test_users_are_isolated(app):
    alice, bob = app.test_client(), app.test_client()
    register(alice)
    app_id = create(alice)["id"]
    register(bob, "bobby", "password2")
    assert bob.get(f"/api/applications/{app_id}").status_code == 404
    assert call(bob, "put", f"/api/applications/{app_id}", job()).status_code == 404
    assert call(bob, "delete", f"/api/applications/{app_id}").status_code == 404
    assert call(bob, "post", f"/api/applications/{app_id}/move", {"status": "applied", "index": 0}).status_code == 404
    assert bob.get("/api/applications").get_json()["applications"] == []


def test_csv_export_is_formula_safe(client):
    register(client)
    create(client, notes='=HYPERLINK("http://evil")')
    response = client.get("/api/export.csv")
    text = response.get_data(as_text=True)
    assert response.mimetype == "text/csv" and "'=HYPERLINK" in text and text.startswith("Company,Role")
