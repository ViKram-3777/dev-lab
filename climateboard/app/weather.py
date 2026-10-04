"""Pure functions: Open-Meteo payloads -> dashboard report, insights and unit conversion.

No network or database access here, so everything is easy to unit-test.
All calculations use metric units; `localize()` converts for display at the very end.
"""
import copy
import math

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

# WMO weather interpretation codes -> (label, icon kind)
WEATHER_CODES = {
    0: ("Clear sky", "clear"), 1: ("Mainly clear", "clear"), 2: ("Partly cloudy", "partly"), 3: ("Overcast", "cloudy"),
    45: ("Fog", "fog"), 48: ("Rime fog", "fog"),
    51: ("Light drizzle", "drizzle"), 53: ("Drizzle", "drizzle"), 55: ("Dense drizzle", "drizzle"),
    56: ("Freezing drizzle", "drizzle"), 57: ("Heavy freezing drizzle", "drizzle"),
    61: ("Light rain", "rain"), 63: ("Rain", "rain"), 65: ("Heavy rain", "rain"),
    66: ("Freezing rain", "rain"), 67: ("Heavy freezing rain", "rain"),
    71: ("Light snow", "snow"), 73: ("Snow", "snow"), 75: ("Heavy snow", "snow"), 77: ("Snow grains", "snow"),
    80: ("Light showers", "rain"), 81: ("Showers", "rain"), 82: ("Violent showers", "rain"),
    85: ("Snow showers", "snow"), 86: ("Heavy snow showers", "snow"),
    95: ("Thunderstorm", "storm"), 96: ("Thunderstorm with hail", "storm"), 99: ("Thunderstorm with heavy hail", "storm"),
}
HEAVY_PRECIP_CODES = {65, 67, 75, 82, 86}

US_AQI_BANDS = [  # (upper bound, label, level, advice)
    (50, "Good", "good", "Air quality is satisfactory. Enjoy your time outdoors."),
    (100, "Moderate", "moderate", "Acceptable, but unusually sensitive people should limit long outdoor exertion."),
    (150, "Unhealthy for sensitive groups", "sensitive",
     "Children, older adults and people with asthma should reduce prolonged outdoor exertion."),
    (200, "Unhealthy", "unhealthy", "Everyone may feel effects. Limit prolonged outdoor exertion."),
    (300, "Very unhealthy", "very-unhealthy", "Avoid outdoor exertion and keep windows closed."),
    (math.inf, "Hazardous", "hazardous", "Stay indoors and use an air purifier if you have one."),
]
UNIT_LABELS = {
    "metric": {"temp": "°C", "speed": "km/h", "precip": "mm", "pressure": "hPa"},
    "imperial": {"temp": "°F", "speed": "mph", "precip": "in", "pressure": "inHg"},
}


# ------------------------------------------------------------------ small helpers
def _num(value, digits=1):
    """Float rounded to `digits`, or None for missing/invalid values (Open-Meteo sends null)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else round(number, digits)


def _at(series, index):
    return series[index] if series and 0 <= index < len(series) else None


def _hour_index(times, now_hour):
    """Index of the first hourly slot at or after the current hour."""
    return next((i for i, t in enumerate(times) if t >= now_hour), 0)


def describe_weather(code, is_day=True):
    label, kind = WEATHER_CODES.get(code, ("Unknown", "cloudy"))
    icon = f"{kind}-{'day' if is_day else 'night'}" if kind in ("clear", "partly") else kind
    return {"code": code, "label": label, "icon": icon}


def compass(degrees):
    return None if degrees is None else COMPASS[round(degrees / 22.5) % 16]


def aqi_category(aqi):
    if aqi is None:
        return None
    for upper, label, level, advice in US_AQI_BANDS:
        if aqi <= upper:
            return {"label": label, "level": level, "advice": advice}


def uv_category(uv):
    if uv is None:
        return None
    for upper, label in ((3, "Low"), (6, "Moderate"), (8, "High"), (11, "Very high")):
        if uv < upper:
            return label
    return "Extreme"


def normalize_places(results):
    places = []
    for item in results:
        if item.get("latitude") is None or item.get("longitude") is None:
            continue
        name, region, country = item.get("name", ""), item.get("admin1"), item.get("country")
        parts = [name] + [p for p in (region if region != name else None, country) if p]
        places.append({"id": item.get("id"), "name": name, "region": region, "country": country,
                       "label": ", ".join(parts), "lat": item["latitude"], "lon": item["longitude"],
                       "timezone": item.get("timezone")})
    return places


# ---------------------------------------------------------------------- insights
def _comfort_penalty(feels):
    if feels is None:
        return 0
    if feels < 18:
        return min(50, (18 - feels) * 3)
    return min(50, (feels - 27) * 4) if feels > 27 else 0


def _aqi_penalty(aqi):
    return 0 if aqi is None or aqi <= 50 else min(40, (aqi - 50) * 0.3)


def outdoor_score(current, rain_probability, aqi):
    """0-100 'how nice is it outside right now' score with a readable label."""
    penalty = _comfort_penalty(current["feels_like"]) + (rain_probability or 0) * 0.3 + _aqi_penalty(aqi)
    wind = current["wind"]["speed"] or 0
    if wind > 30:
        penalty += min(20, (wind - 30) * 0.5)
    if (current["code"] or 0) >= 95:
        penalty += 40
    if current["is_day"] and (current["uv"] or 0) >= 8:
        penalty += 10
    score = max(0, min(100, round(100 - penalty)))
    return {"score": score, "label": "Great" if score >= 80 else "Good" if score >= 60 else "Fair" if score >= 40 else "Poor"}


def best_time(hourly):
    """The most pleasant daylight hour in the next 24h (comfort, rain chance, air quality)."""
    best, best_cost = None, None
    for hour in hourly:
        if not hour["is_day"]:
            continue
        cost = (_comfort_penalty(hour["feels_like"]) + (hour["precip_prob"] or 0) * 0.4
                + _aqi_penalty(hour["aqi"]) + (50 if (hour["code"] or 0) >= 95 else 0))
        if best_cost is None or cost < best_cost:
            best, best_cost = hour, cost
    if best is None:
        return None
    return {key: best[key] for key in ("time", "temp", "precip_prob", "aqi", "icon")}


def clothing_tip(feels, rain_probability, wind, uv_max):
    if feels is None:
        tips = ["Check the temperature before heading out."]
    elif feels < 5:
        tips = ["Heavy coat, gloves and a hat."]
    elif feels < 12:
        tips = ["A warm jacket is a good idea."]
    elif feels < 18:
        tips = ["Bring a light jacket or sweater."]
    elif feels < 27:
        tips = ["T-shirt weather."]
    elif feels < 33:
        tips = ["Light, breathable clothes."]
    else:
        tips = ["Stay cool and hydrated; avoid the midday sun."]
    if (rain_probability or 0) >= 50:
        tips.append("Carry an umbrella or rain jacket.")
    if (wind or 0) >= 35:
        tips.append("It is windy; secure loose items.")
    if (uv_max or 0) >= 6:
        tips.append("Use sunscreen and sunglasses.")
    return " ".join(tips)


def build_alerts(current, hourly, daily_today, air):
    alerts = []
    next_day = hourly[:24]
    feels = [h["feels_like"] for h in next_day if h["feels_like"] is not None]
    if feels and max(feels) >= 40:
        alerts.append({"level": "danger", "title": "Extreme heat", "detail": "Dangerously high feels-like temperatures expected. Avoid strenuous activity outdoors."})
    elif feels and max(feels) >= 35:
        alerts.append({"level": "warning", "title": "Very hot", "detail": "Hot conditions today. Drink water and take breaks in the shade."})
    if feels and min(feels) <= -10:
        alerts.append({"level": "danger", "title": "Severe cold", "detail": "Very low feels-like temperatures. Limit time outside and cover exposed skin."})
    elif feels and min(feels) <= 0:
        alerts.append({"level": "warning", "title": "Freezing conditions", "detail": "Temperatures near or below freezing. Watch for ice on roads and paths."})
    codes = {h["code"] for h in next_day if h["code"] is not None} | {current["code"]}
    if any(c >= 95 for c in codes if c is not None):
        alerts.append({"level": "danger", "title": "Thunderstorms", "detail": "Thunderstorms are possible in the next 24 hours. Seek shelter if you hear thunder."})
    elif codes & HEAVY_PRECIP_CODES:
        alerts.append({"level": "warning", "title": "Heavy precipitation", "detail": "Heavy rain or snow is possible in the next 24 hours."})
    gust = current["wind"]["gust"] or 0
    if gust >= 90:
        alerts.append({"level": "danger", "title": "Damaging winds", "detail": "Very strong gusts right now. Stay away from trees and loose structures."})
    elif gust >= 60:
        alerts.append({"level": "warning", "title": "Strong gusts", "detail": "Gusty winds. Secure loose objects outdoors."})
    if (daily_today.get("uv_max") or 0) >= 8:
        alerts.append({"level": "warning", "title": "Very high UV", "detail": "Use sunscreen, a hat and sunglasses, and limit midday sun exposure."})
    aqi = air["aqi"] if air else None
    if aqi is not None and aqi >= 151:
        alerts.append({"level": "danger", "title": "Unhealthy air", "detail": air["category"]["advice"]})
    elif aqi is not None and aqi >= 101:
        alerts.append({"level": "warning", "title": "Poor air quality", "detail": air["category"]["advice"]})
    if current["code"] in (45, 48):
        alerts.append({"level": "info", "title": "Fog", "detail": "Reduced visibility. Drive carefully."})
    return alerts


# ----------------------------------------------------------------------- report
def build_report(forecast, air, location):
    """Combine forecast + (optional) air quality into one compact metric report."""
    current, hourly, daily = forecast.get("current") or {}, forecast.get("hourly") or {}, forecast.get("daily") or {}
    if not (current.get("time") and hourly.get("time") and daily.get("time")):
        raise ValueError("incomplete forecast response")
    now_hour = current["time"][:13] + ":00"
    is_day = bool(current.get("is_day"))

    air_current = (air or {}).get("current") or {}
    air_hourly = (air or {}).get("hourly") or {}
    aqi_by_time = dict(zip(air_hourly.get("time") or [], air_hourly.get("us_aqi") or []))

    wind_speed = _num(current.get("wind_speed_10m"))
    cur = {
        "time": current["time"], "temp": _num(current.get("temperature_2m")),
        "feels_like": _num(current.get("apparent_temperature")), "humidity": _num(current.get("relative_humidity_2m"), 0),
        "is_day": is_day, "cloud_cover": _num(current.get("cloud_cover"), 0), "pressure": _num(current.get("pressure_msl"), 0),
        "precip": _num(current.get("precipitation")), "uv": _num(current.get("uv_index")),
        "wind": {"speed": wind_speed, "gust": _num(current.get("wind_gusts_10m")),
                 "direction": _num(current.get("wind_direction_10m"), 0), "compass": compass(_num(current.get("wind_direction_10m"), 0))},
        **describe_weather(current.get("weather_code"), is_day),
    }
    cur["uv_category"] = uv_category(cur["uv"])

    times = hourly["time"]
    start = _hour_index(times, now_hour)
    hours = []
    for i in range(start, min(start + 24, len(times))):
        hour_is_day = bool(_at(hourly.get("is_day"), i))
        hours.append({
            "time": times[i], "temp": _num(_at(hourly.get("temperature_2m"), i)),
            "feels_like": _num(_at(hourly.get("apparent_temperature"), i)),
            "precip_prob": _num(_at(hourly.get("precipitation_probability"), i), 0), "is_day": hour_is_day,
            "aqi": _num(aqi_by_time.get(times[i]), 0), **describe_weather(_at(hourly.get("weather_code"), i), hour_is_day)})

    days = []
    for i in range(min(7, len(daily["time"]))):
        days.append({
            "date": daily["time"][i], "tmax": _num(_at(daily.get("temperature_2m_max"), i)),
            "tmin": _num(_at(daily.get("temperature_2m_min"), i)),
            "precip_prob": _num(_at(daily.get("precipitation_probability_max"), i), 0),
            "precip_sum": _num(_at(daily.get("precipitation_sum"), i)), "uv_max": _num(_at(daily.get("uv_index_max"), i)),
            "wind_max": _num(_at(daily.get("wind_speed_10m_max"), i)),
            "sunrise": _at(daily.get("sunrise"), i), "sunset": _at(daily.get("sunset"), i),
            **describe_weather(_at(daily.get("weather_code"), i), True)})

    air_block = None
    if air_current:
        aqi = _num(air_current.get("us_aqi"), 0)
        air_times = air_hourly.get("time") or []
        a_start = _hour_index(air_times, now_hour)
        air_block = {
            "aqi": aqi, "category": aqi_category(aqi), "pm2_5": _num(air_current.get("pm2_5")),
            "pm10": _num(air_current.get("pm10")), "no2": _num(air_current.get("nitrogen_dioxide")),
            "o3": _num(air_current.get("ozone")), "so2": _num(air_current.get("sulphur_dioxide")),
            "co": _num(air_current.get("carbon_monoxide"), 0),
            "hourly": [{"time": air_times[i], "aqi": _num(_at(air_hourly.get("us_aqi"), i), 0)}
                       for i in range(a_start, min(a_start + 24, len(air_times)))]}

    rain_3h = max([h["precip_prob"] or 0 for h in hours[:3]] or [0])
    rain_12h = max([h["precip_prob"] or 0 for h in hours[:12]] or [0])
    today = days[0] if days else {}
    aqi_now = air_block["aqi"] if air_block else None
    return {
        "location": {**location, "timezone": forecast.get("timezone")},
        "current": cur, "hourly": hours, "daily": days, "air": air_block,
        "insights": {
            "outdoor": outdoor_score(cur, rain_3h, aqi_now), "best_time": best_time(hours),
            "clothing": clothing_tip(cur["feels_like"], rain_12h, wind_speed, today.get("uv_max")),
            "alerts": build_alerts(cur, hours, today, air_block)},
    }


# -------------------------------------------------------------------- unit conversion
def _c_to_f(c): return None if c is None else round(c * 9 / 5 + 32, 1)
def _kmh_to_mph(v): return None if v is None else round(v * 0.621371, 1)
def _mm_to_in(v): return None if v is None else round(v * 0.0393701, 2)
def _hpa_to_inhg(v): return None if v is None else round(v * 0.02953, 2)


def localize(report, units):
    """Return a copy of the metric report converted for display. Never mutates the cached original."""
    out = copy.deepcopy(report)
    out["unit_system"] = units
    out["units"] = dict(UNIT_LABELS[units])
    if units == "metric":
        return out
    cur = out["current"]
    for key in ("temp", "feels_like"):
        cur[key] = _c_to_f(cur[key])
    cur["wind"]["speed"], cur["wind"]["gust"] = _kmh_to_mph(cur["wind"]["speed"]), _kmh_to_mph(cur["wind"]["gust"])
    cur["pressure"], cur["precip"] = _hpa_to_inhg(cur["pressure"]), _mm_to_in(cur["precip"])
    for hour in out["hourly"]:
        hour["temp"], hour["feels_like"] = _c_to_f(hour["temp"]), _c_to_f(hour["feels_like"])
    for day in out["daily"]:
        day["tmax"], day["tmin"] = _c_to_f(day["tmax"]), _c_to_f(day["tmin"])
        day["precip_sum"], day["wind_max"] = _mm_to_in(day["precip_sum"]), _kmh_to_mph(day["wind_max"])
    if out["insights"]["best_time"]:
        out["insights"]["best_time"]["temp"] = _c_to_f(out["insights"]["best_time"]["temp"])
    return out
