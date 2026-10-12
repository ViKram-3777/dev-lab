import copy
from datetime import datetime

import pytest

from app.weather import (aqi_category, best_time, build_report, clothing_tip, compass, describe_weather,
                         localize, normalize_places, outdoor_score, uv_category)
from tests.fixtures import NOW, make_air, make_forecast, make_places

LOCATION = {"lat": 18.52, "lon": 73.86}


def report(**kwargs):
    air = kwargs.pop("air", make_air())
    return build_report(make_forecast(**kwargs), air, LOCATION)


def test_weather_codes_and_night_icons():
    assert describe_weather(0, True)["icon"] == "clear-day"
    assert describe_weather(0, False)["icon"] == "clear-night"
    assert describe_weather(95)["icon"] == "storm" and describe_weather(63)["label"] == "Rain"
    assert describe_weather(12345)["label"] == "Unknown" and describe_weather(None)["icon"] == "cloudy"


def test_compass_and_categories():
    assert [compass(d) for d in (0, 90, 250, 359)] == ["N", "E", "WSW", "N"] and compass(None) is None
    labels = {a: aqi_category(a)["label"] for a in (0, 50, 51, 100, 101, 150, 151, 200, 201, 300, 301)}
    assert labels[50] == "Good" and labels[51] == "Moderate" and labels[150] == "Unhealthy for sensitive groups"
    assert labels[151] == "Unhealthy" and labels[300] == "Very unhealthy" and labels[301] == "Hazardous"
    assert aqi_category(None) is None
    assert [uv_category(x) for x in (0, 2.9, 3, 7, 8, 11, 14)] == ["Low", "Low", "Moderate", "High", "Very high", "Extreme", "Extreme"]


def test_report_shape_and_hourly_window():
    data = report()
    assert len(data["hourly"]) == 24 and data["hourly"][0]["time"] == "2026-12-03T14:00"  # starts at the current hour
    assert len(data["daily"]) == 7 and data["current"]["is_day"] is True
    assert data["current"]["wind"]["compass"] == "WSW" and data["current"]["icon"] == "clear-day"
    assert data["air"]["aqi"] == 42 and data["air"]["category"]["level"] == "good" and len(data["air"]["hourly"]) == 24
    assert data["hourly"][0]["aqi"] is not None  # air quality merged into the hourly rows by timestamp


def test_missing_air_and_null_values_are_handled():
    assert report(air=None)["air"] is None
    forecast = make_forecast()
    forecast["current"]["relative_humidity_2m"] = None
    forecast["hourly"]["temperature_2m"][14] = None
    built = build_report(forecast, None, LOCATION)
    assert built["current"]["humidity"] is None and built["hourly"][0]["temp"] is None
    with pytest.raises(ValueError):
        build_report({"current": {}}, None, LOCATION)


def test_outdoor_score_ordering():
    nice = report(base_temp=22, feels_offset=0)["insights"]["outdoor"]
    bad = report(base_temp=22, code=95, wind=55, air=make_air(aqi=190))["insights"]["outdoor"]
    assert nice["score"] >= 80 and nice["label"] == "Great"
    assert bad["score"] < 40 and bad["label"] == "Poor"


def test_best_time_prefers_daylight_comfort_and_low_rain():
    forecast = make_forecast(base_temp=22, feels_offset=0)
    forecast["hourly"]["precipitation_probability"][15] = 90  # rainy 3pm
    hours = build_report(forecast, make_air(), LOCATION)["hourly"]
    choice = best_time(hours)
    assert choice["time"] != "2026-12-03T15:00" and choice["precip_prob"] < 90
    assert all(h["is_day"] for h in hours if h["time"] == choice["time"])
    assert best_time([{**h, "is_day": False} for h in hours]) is None


def test_alerts():
    titles = lambda r: {a["title"] for a in r["insights"]["alerts"]}  # noqa: E731
    assert titles(report(base_temp=22, feels_offset=0)) == set()
    assert "Extreme heat" in titles(report(base_temp=39, feels_offset=5))
    assert "Thunderstorms" in titles(report(hourly_code=95))
    assert "Heavy precipitation" in titles(report(code=65))
    assert "Strong gusts" in titles(report(gust=65)) and "Damaging winds" in titles(report(gust=95))
    assert "Very high UV" in titles(report(uv=9))
    assert "Unhealthy air" in titles(report(air=make_air(aqi=170))) and "Poor air quality" in titles(report(air=make_air(aqi=120)))
    assert titles(report(base_temp=8, feels_offset=-2)) == {"Freezing conditions"}  # overnight feels-like about -6
    assert "Severe cold" in titles(report(base_temp=-2, feels_offset=-2))  # overnight feels-like about -10
    assert "Fog" in titles(report(code=45))


def test_clothing_tip():
    assert "Heavy coat" in clothing_tip(2, 0, 5, 1)
    tip = clothing_tip(35, 70, 40, 8)
    assert "Stay cool" in tip and "umbrella" in tip and "windy" in tip and "sunscreen" in tip
    assert "T-shirt" in clothing_tip(22, 0, 5, 1) and "Check the temperature" in clothing_tip(None, 0, 0, 0)


def test_localize_imperial_without_mutating_cache():
    metric = report(base_temp=0, feels_offset=0, wind=100, gust=100)
    original = copy.deepcopy(metric)
    imperial = localize(metric, "imperial")
    assert metric == original  # the cached metric report is untouched
    assert imperial["current"]["temp"] == 32.0 and imperial["current"]["wind"]["speed"] == 62.1
    assert imperial["units"]["temp"] == "°F" and imperial["unit_system"] == "imperial"
    assert imperial["daily"][0]["tmax"] > metric["daily"][0]["tmax"]
    assert localize(metric, "metric")["units"]["speed"] == "km/h"


def test_normalize_places():
    places = normalize_places(make_places() + [{"name": "Broken"}])
    assert len(places) == 2 and places[0]["label"] == "Pune, Maharashtra, India"
    assert places[1]["label"] == "Pune, Greece"  # region equal to the name is not repeated
