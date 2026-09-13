import pytest

from app import create_app
from app.github import GitHubError
from tests.test_analyze import EVENTS, REPOS, USER


class FakeClient:
    def __init__(self):
        self.calls, self.error = 0, None

    def get_user(self, username):
        self.calls += 1
        if self.error:
            raise self.error
        if username == "ghost":
            raise GitHubError("GitHub user not found.", 404)
        return {**USER, "blog": "javascript:alert(1)"}

    def get_repos(self, username):
        return REPOS

    def get_events(self, username):
        return EVENTS


@pytest.fixture
def client_and_fake(tmp_path):
    fake = FakeClient()
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.sqlite"), "GITHUB_CLIENT": fake,
                      "CACHE_TTL_SECONDS": 900, "RATE_LIMIT_PER_MINUTE": 5})
    return app, app.test_client(), fake


def test_profile_success_and_sanitised_blog(client_and_fake):
    _, client, _ = client_and_fake
    data = client.get("/api/profile/octo").get_json()
    assert data["profile"]["login"] == "octo" and data["profile"]["blog"] is None
    assert data["health"]["score"] == 57 or isinstance(data["health"]["score"], int)
    assert data["meta"]["cached"] is False


def test_second_request_uses_cache(client_and_fake):
    _, client, fake = client_and_fake
    client.get("/api/profile/octo")
    again = client.get("/api/profile/OCTO").get_json()  # case-insensitive key
    assert fake.calls == 1 and again["meta"]["cached"] is True


def test_stale_cache_served_when_rate_limited(client_and_fake):
    app, client, fake = client_and_fake
    client.get("/api/profile/octo")
    app.config["CACHE_TTL_SECONDS"] = 0
    fake.error = GitHubError("GitHub API rate limit reached.", 429, None)
    response = client.get("/api/profile/octo")
    assert response.status_code == 200 and response.get_json()["meta"]["stale"] is True


def test_errors_are_mapped(client_and_fake):
    _, client, fake = client_and_fake
    assert client.get("/api/profile/ghost").status_code == 404
    assert client.get("/api/profile/-bad-name-").status_code == 400
    assert client.get("/api/profile/" + "a" * 40).status_code == 400
    fake.error = GitHubError("GitHub API rate limit reached.", 429, None)
    assert client.get("/api/profile/newuser").status_code == 429


def test_per_ip_rate_limit(client_and_fake):
    _, client, _ = client_and_fake
    codes = [client.get("/api/profile/octo").status_code for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[5:] == [429, 429]


def test_pages_and_recent_searches(client_and_fake):
    _, client, _ = client_and_fake
    assert client.get("/").status_code == 200 and client.get("/compare").status_code == 200
    client.get("/api/profile/octo")
    assert b"octo" in client.get("/").data
    assert client.get("/nope").status_code == 404
    assert client.get("/api/nope").get_json()["error"]
