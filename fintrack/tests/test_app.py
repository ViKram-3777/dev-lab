import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "SECRET_KEY": "test", "DATABASE": str(tmp_path / "test.sqlite")})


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


def tx(**overrides):
    data = {"type": "expense", "amount": 250.5, "category": "Food", "description": "Lunch", "date": "2026-11-05"}
    data.update(overrides)
    return data


def test_pages_require_login(client):
    assert client.get("/dashboard").status_code == 302
    assert client.get("/api/summary").status_code == 401


def test_register_validation_and_duplicate(client):
    assert b"at least 8 characters" in client.post("/register", data={
        "username": "bob", "password": "short", "confirm": "short", "csrf_token": token(client)}).data
    assert register(client).status_code == 302
    client.post("/logout", data={"csrf_token": token(client)})
    assert b"already taken" in register(client).data


def test_login_flow(client):
    register(client)
    client.post("/logout", data={"csrf_token": token(client)})
    bad = client.post("/login", data={"username": "alice", "password": "wrong", "csrf_token": token(client)})
    assert b"Incorrect username or password" in bad.data
    good = client.post("/login", data={"username": "alice", "password": "password1", "csrf_token": token(client)})
    assert good.status_code == 302 and client.get("/dashboard").status_code == 200


def test_csrf_is_enforced(client):
    register(client)
    assert client.post("/api/transactions", json=tx()).status_code == 400


def test_transaction_crud(client):
    register(client)
    created = call(client, "post", "/api/transactions", tx())
    assert created.status_code == 201
    tx_id = created.get_json()["id"]
    assert call(client, "put", f"/api/transactions/{tx_id}", tx(amount=300)).status_code == 200
    rows = client.get("/api/transactions?month=2026-11").get_json()["transactions"]
    assert len(rows) == 1 and rows[0]["amount"] == 300
    assert client.get("/api/transactions?q=lunch").get_json()["transactions"][0]["id"] == tx_id
    assert call(client, "delete", f"/api/transactions/{tx_id}").status_code == 204
    assert call(client, "delete", f"/api/transactions/{tx_id}").status_code == 404


@pytest.mark.parametrize("bad", [
    {"amount": 0}, {"amount": -5}, {"amount": "abc"}, {"amount": "nan"}, {"type": "transfer"},
    {"category": "Salary"}, {"date": "2026-13-45"}, {"description": "x" * 121},
])
def test_transaction_validation(client, bad):
    register(client)
    response = call(client, "post", "/api/transactions", tx(**bad))
    assert response.status_code == 422 and response.get_json()["fields"]


def test_summary_budgets_and_trend(client):
    register(client)
    call(client, "post", "/api/transactions", tx(type="income", category="Salary", amount=1000, description=""))
    call(client, "post", "/api/transactions", tx(amount=200))
    call(client, "post", "/api/transactions", tx(amount=100, date="2026-10-02"))
    assert call(client, "post", "/api/budgets", {"category": "Food", "limit": 150}).status_code == 201
    call(client, "post", "/api/budgets", {"category": "Food", "limit": 400})  # upsert, not duplicate
    data = client.get("/api/summary?month=2026-11").get_json()
    assert (data["income"], data["expense"], data["balance"], data["savings_rate"]) == (1000, 200, 800, 80.0)
    assert data["by_category"] == [{"category": "Food", "total": 200}]
    assert len(data["trend"]) == 6 and data["trend"][-2]["expense"] == 100
    assert len(data["budgets"]) == 1 and data["budgets"][0]["limit"] == 400 and data["budgets"][0]["spent"] == 200
    assert client.get("/api/summary?month=nope").status_code == 400


def test_budget_validation(client):
    register(client)
    assert call(client, "post", "/api/budgets", {"category": "Salary", "limit": 5}).status_code == 422
    assert call(client, "post", "/api/budgets", {"category": "Food", "limit": 0}).status_code == 422


def test_users_cannot_touch_each_others_data(app):
    alice, bob = app.test_client(), app.test_client()
    register(alice)
    tx_id = call(alice, "post", "/api/transactions", tx()).get_json()["id"]
    register(bob, "bobby", "password2")
    assert call(bob, "put", f"/api/transactions/{tx_id}", tx()).status_code == 404
    assert call(bob, "delete", f"/api/transactions/{tx_id}").status_code == 404
    assert bob.get("/api/transactions").get_json()["transactions"] == []


def test_csv_export_neutralises_formulas(client):
    register(client)
    call(client, "post", "/api/transactions", tx(description="=HYPERLINK(\"http://evil\")"))
    response = client.get("/api/export.csv?month=2026-11")
    assert response.mimetype == "text/csv" and "'=HYPERLINK" in response.get_data(as_text=True)
