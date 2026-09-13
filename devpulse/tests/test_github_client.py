import pytest
import requests

from app.github import GitHubClient, GitHubError


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body if body is not None else [], headers or {}

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, *responses):
        self.headers, self.responses, self.calls = {}, list(responses), []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_token_sets_auth_header():
    assert GitHubClient(token="abc", session=FakeSession()).session.headers["Authorization"] == "Bearer abc"
    assert "Authorization" not in GitHubClient(session=FakeSession()).session.headers


def test_pagination_stops_on_short_page():
    session = FakeSession(FakeResponse(body=[{}] * 100), FakeResponse(body=[{}] * 5))
    assert len(GitHubClient(session=session).get_repos("octo")) == 105
    assert [call[1]["page"] for call in session.calls] == [1, 2]


def test_not_found_and_rate_limit_and_network_errors():
    with pytest.raises(GitHubError) as exc:
        GitHubClient(session=FakeSession(FakeResponse(404))).get_user("x")
    assert exc.value.status == 404
    limited = FakeResponse(403, headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1800000000"})
    with pytest.raises(GitHubError) as exc:
        GitHubClient(session=FakeSession(limited)).get_user("x")
    assert exc.value.status == 429 and exc.value.reset_at == 1800000000
    with pytest.raises(GitHubError) as exc:
        GitHubClient(session=FakeSession(requests.ConnectionError())).get_user("x")
    assert exc.value.status == 502


def test_events_404_degrades_to_empty():
    assert GitHubClient(session=FakeSession(FakeResponse(404))).get_events("x") == []
