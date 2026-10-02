"""Client for the free Open-Meteo APIs (geocoding, forecast, air quality). No API key required."""
import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

CURRENT_VARS = ("temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,"
                "cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,uv_index")
HOURLY_VARS = "temperature_2m,apparent_temperature,precipitation_probability,weather_code,is_day"
DAILY_VARS = ("weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,uv_index_max,"
              "precipitation_sum,precipitation_probability_max,wind_speed_10m_max")
AIR_CURRENT_VARS = "us_aqi,pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone"


class UpstreamError(Exception):
    """A problem talking to Open-Meteo that is safe to show to the user."""

    def __init__(self, message, status=502):
        super().__init__(message)
        self.message = message
        self.status = status


class OpenMeteoClient:
    def __init__(self, session=None, timeout=10):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": "ClimateBoard-portfolio-app"})
        self.timeout = timeout

    def _get(self, url, params):
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise UpstreamError("Could not reach the weather service. Please try again.") from exc
        if response.status_code == 429:
            raise UpstreamError("The weather service is busy. Please try again in a minute.", 429)
        if not response.ok:
            raise UpstreamError(f"The weather service returned an error ({response.status_code}).")
        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamError("The weather service sent an unreadable response.") from exc

    def search_places(self, query, count=6):
        data = self._get(GEOCODING_URL, {"name": query, "count": count, "language": "en", "format": "json"})
        return data.get("results") or []  # key is absent when nothing matches

    def get_forecast(self, latitude, longitude):
        """Always metric; unit conversion happens in our own code so one cache entry serves everyone."""
        return self._get(FORECAST_URL, {
            "latitude": latitude, "longitude": longitude, "timezone": "auto", "forecast_days": 7,
            "current": CURRENT_VARS, "hourly": HOURLY_VARS, "daily": DAILY_VARS,
            "temperature_unit": "celsius", "wind_speed_unit": "kmh", "precipitation_unit": "mm"})

    def get_air_quality(self, latitude, longitude):
        return self._get(AIR_QUALITY_URL, {
            "latitude": latitude, "longitude": longitude, "timezone": "auto", "forecast_days": 2,
            "current": AIR_CURRENT_VARS, "hourly": "us_aqi"})
