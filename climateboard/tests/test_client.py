import pytest
import requests

from app.openmeteo import OpenMeteoClient, UpstreamError


class FakeResponse:
    def __init__(self, status=200, body=None, bad_json=False):
        self.status_code, self._body, self._bad = status, body if body is not None else {}, bad_json

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        if self._bad:
            raise ValueError("not json")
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


def test_search_handles_missing_results_key():
    assert OpenMeteoClient(session=FakeSession(FakeResponse(body={"generationtime_ms": 0.2}))).search_places("zzzz") == []


def test_forecast_requests_metric_and_expected_variables():
    session = FakeSession(FakeResponse(body={"ok": True}))
    OpenMeteoClient(session=session).get_forecast(18.5, 73.8)
    url, params = session.calls[0]
    assert "api.open-meteo.com" in url and params["timezone"] == "auto" and params["temperature_unit"] == "celsius"
    assert "weather_code" in params["current"] and "precipitation_probability" in params["hourly"]


@pytest.mark.parametrize("response, status", [
    (FakeResponse(429), 429), (FakeResponse(500), 502), (FakeResponse(400, {"error": True}), 502),
    (FakeResponse(bad_json=True), 502), (requests.ConnectionError(), 502), (requests.Timeout(), 502)])
def test_failures_become_user_safe_errors(response, status):
    with pytest.raises(UpstreamError) as exc:
        OpenMeteoClient(session=FakeSession(response)).get_air_quality(1, 2)
    assert exc.value.status == status and exc.value.message
