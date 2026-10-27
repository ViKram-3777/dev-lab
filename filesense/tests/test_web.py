import pytest

pytest.importorskip("flask")

from filesense.executor import apply_plan  # noqa: E402
from filesense.planner import build_plan  # noqa: E402
from filesense.web import create_app  # noqa: E402
from tests.conftest import make_config, make_file  # noqa: E402


@pytest.fixture
def env(tmp_path, journal):
    from filesense.config import parse_config
    inbox = tmp_path / "inbox"
    make_file(inbox, "a.jpg", "AAA"), make_file(inbox, "b.pdf", "BB"), make_file(inbox, "c.xyz")
    config = parse_config({
        "settings": {"min_age_seconds": 0},
        "rules": [{"name": "Images", "destination": "Images/{year}", "match": {"extensions": ["jpg"]}},
                  {"name": "Docs", "destination": "Docs", "match": {"extensions": ["pdf"]}}],
        "folders": [{"name": "Inbox", "source": str(inbox)}, {"name": "Gone", "source": str(tmp_path / "missing")}]})
    app = create_app(config, journal)
    client = app.test_client()
    client.get("/")  # establishes the session
    with client.session_transaction() as sess:
        token = sess["csrf"]
    return client, {"X-CSRF-Token": token}, inbox, journal, config


def test_pages_render_and_unknown_run_is_404(env):
    client, _, _, _, _ = env
    for path in ("/", "/runs", "/folders", "/rules"):
        assert client.get(path).status_code == 200
    assert client.get("/runs/999").status_code == 404 and client.get("/nope").status_code == 404
    assert client.get("/api/nope").get_json()["error"]


def test_host_header_is_checked_against_dns_rebinding(env):
    client, _, _, _, _ = env
    assert client.get("/api/stats", headers={"Host": "evil.example.com"}).status_code == 400
    assert client.get("/api/stats", headers={"Host": "127.0.0.1:5000"}).status_code == 200
    assert client.get("/api/stats", headers={"Host": "[::1]:5000"}).status_code == 200


def test_post_requires_csrf_token(env):
    client, headers, _, _, _ = env
    assert client.post("/api/folders/Inbox/organize").status_code == 400
    assert client.post("/api/folders/Inbox/organize", headers={"X-CSRF-Token": "wrong"}).status_code == 400
    assert client.post("/api/runs/1/undo").status_code == 400
    assert client.post("/api/folders/Inbox/organize", headers=headers).status_code == 200


def test_preview_then_organize_then_undo(env):
    client, headers, inbox, journal, _ = env
    plan = client.get("/api/folders/Inbox/plan").get_json()
    assert plan["summary"]["files"] == 2 and {i["rule"] for i in plan["items"]} == {"Images", "Docs"}
    assert plan["items"][0]["file"] in ("a.jpg", "b.pdf") and (inbox / "a.jpg").exists()  # preview moved nothing

    done = client.post("/api/folders/Inbox/organize", headers=headers).get_json()
    assert done["done"] == 2 and done["failed"] == 0 and not (inbox / "a.jpg").exists()
    stats = client.get("/api/stats").get_json()
    assert stats["files"] == 2 and len(stats["per_day"]) == 14 and stats["recent"][0]["id"] == done["run_id"]
    detail = client.get(f"/api/runs/{done['run_id']}").get_json()
    assert len(detail["operations"]) == 2 and detail["run"]["done"] == 2

    undo = client.post(f"/api/runs/{done['run_id']}/undo", headers=headers).get_json()
    assert undo["undone"] == 2 and (inbox / "a.jpg").read_text() == "AAA"
    assert client.post(f"/api/runs/{done['run_id']}/undo", headers=headers).status_code == 409
    assert client.post("/api/runs/999/undo", headers=headers).status_code == 404


def test_only_configured_folders_are_reachable(env):
    client, headers, _, _, _ = env
    assert client.get("/api/folders/..%2Fetc/plan").status_code == 404
    assert client.get("/api/folders/Unknown/plan").status_code == 404
    assert client.post("/api/folders/Unknown/organize", headers=headers).status_code == 404
    gone = client.get("/api/folders/Gone/plan")
    assert gone.status_code == 409 and "does not exist" in gone.get_json()["error"]
    folders = {f["name"]: f["exists"] for f in client.get("/api/folders").get_json()["folders"]}
    assert folders == {"Inbox": True, "Gone": False}


def test_rules_listing_and_rule_tester(env):
    client, _, _, _, _ = env
    rules = client.get("/api/rules").get_json()
    assert [r["name"] for r in rules["rules"]] == ["Images", "Docs"] and "extension: jpg" in rules["rules"][0]["conditions"]
    hit = client.get("/api/match?name=Photo.JPG&size=2MB&age_days=3").get_json()
    assert hit["matched"] and hit["rule"] == "Images" and hit["destination"].endswith("/Photo.JPG")
    assert client.get("/api/match?name=thing.zzz").get_json() == {"matched": False}
    for query in ("", "name=a/b.jpg", "name=" + "x" * 300, "name=a.jpg&size=lots", "name=a.jpg&age_days=-1", "name=a.jpg&age_days=nan"):
        assert client.get("/api/match?" + query).status_code == 400


def test_security_headers_and_failed_runs_show_in_stats(env):
    client, headers, inbox, journal, config = env
    response = client.get("/")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"] and response.headers["X-Frame-Options"] == "DENY"
    plan = build_plan(inbox, inbox, config)
    (inbox / "a.jpg").unlink()
    apply_plan(plan, journal)
    assert client.get("/api/stats").get_json()["failed"] == 1
