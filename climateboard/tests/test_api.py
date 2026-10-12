import pytest

from app import create_app
from app.openmeteo import UpstreamError
from tests.fixtures import make_air, make_forecast, make_places


class FakeClient:
    def __init__(self):
        self.forecast_calls = self.search_calls = 0
        self.forecast_error = self.air_error = None

    def search_places(self, query, count=6):
        self.search_calls += 1
        return make_places() if "pune" in query.lower() else []

    def get_forecast(self, lat, lon):
        self.forecast_calls += 1
        if self.forecast_error:
            raise self.forecast_error
        return make_forecast()

    def get_air_quality(self, lat, lon):
        if self.air_error:
            raise self.air_error
        return make_air()


@pytest.fixture
def setup(tmp_path):
    fake = FakeClient()
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.sqlite"), "OPENMETEO_CLIENT": fake,
                      "CACHE_TTL_SECONDS": 600, "RATE_LIMIT_PER_MINUTE": 100})
    return app, app.test_client(), fake


def test_search_validation_results_and_cache(setup):
    _, client, fake = setup
    assert client.get("/api/search?q=a").status_code == 400 and client.get("/api/search").status_code == 400
    assert client.get("/api/search?q=" + "x" * 81).status_code == 400
    results = client.get("/api/search?q=Pune").get_json()["results"]
    assert results[0]["label"] == "Pune, Maharashtra, India" and results[0]["lat"] == pytest.approx(18.51957)
    client.get("/api/search?q=%20pune%20")  # same query after normalisation -> served from cache
    assert fake.search_calls == 1
    assert client.get("/api/search?q=nowhere").get_json()["results"] == []


@pytest.mark.parametrize("query", ["", "lat=95&lon=10", "lat=10&lon=181", "lat=abc&lon=1", "lat=nan&lon=1",
                                   "lat=1&lon=inf", "lat=1&lon=1&units=kelvin"])
def test_report_validation(setup, query):
    assert setup[1].get(f"/api/report?{query}").status_code == 400


def test_report_success_units_and_name(setup):
    _, client, _ = setup
    data = client.get("/api/report?lat=18.52&lon=73.86&name=Pune%00%0A+City").get_json()
    assert data["location"]["name"] == "Pune City" and data["units"]["temp"] == "°C" and data["meta"]["cached"] is False
    assert data["air"]["aqi"] == 42 and len(data["hourly"]) == 24 and len(data["daily"]) == 7
    imperial = client.get("/api/report?lat=18.52&lon=73.86&units=imperial").get_json()
    assert imperial["units"]["temp"] == "°F" and imperial["location"]["name"] == "18.52, 73.86"
    assert imperial["current"]["temp"] == pytest.approx(24 * 9 / 5 + 32, abs=0.1)


def test_report_is_cached_per_location_not_per_name_or_unit(setup):
    _, client, fake = setup
    client.get("/api/report?lat=18.5204&lon=73.8567&name=A")
    again = client.get("/api/report?lat=18.5249&lon=73.8551&units=imperial&name=B").get_json()  # ~same 1 km cell
    assert fake.forecast_calls == 1 and again["meta"]["cached"] is True and again["location"]["name"] == "B"


def test_air_quality_failure_degrades_gracefully(setup):
    _, client, fake = setup
    fake.air_error = UpstreamError("air down")
    response = client.get("/api/report?lat=1&lon=1")
    assert response.status_code == 200 and response.get_json()["air"] is None


def test_upstream_errors_and_stale_fallback(setup):
    app, client, fake = setup
    fake.forecast_error = UpstreamError("busy", 429)
    assert client.get("/api/report?lat=5&lon=5").status_code == 429  # nothing cached yet
    fake.forecast_error = None
    client.get("/api/report?lat=5&lon=5")
    app.config["CACHE_TTL_SECONDS"] = 0
    fake.forecast_error = UpstreamError("down", 502)
    stale = client.get("/api/report?lat=5&lon=5")
    assert stale.status_code == 200 and stale.get_json()["meta"]["stale"] is True


def test_malformed_upstream_payload_is_a_502(setup):
    _, client, fake = setup
    fake.get_forecast = lambda lat, lon: {"current": {}}
    assert client.get("/api/report?lat=9&lon=9").status_code == 502


def test_rate_limit_and_pages(setup):
    app, client, _ = setup
    assert client.get("/").status_code == 200 and client.get("/nope").status_code == 404
    assert client.get("/api/nope").get_json()["error"]
    app.config["RATE_LIMIT_PER_MINUTE"] = 3
    codes = [client.get("/api/search?q=pune").status_code for _ in range(5)]
    assert codes[:3] == [200] * 3 and codes[3:] == [429, 429]
