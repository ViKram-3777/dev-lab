# ClimateBoard — Weather & Air-Quality Dashboard
> **Portfolio Project 4:** ClimateBoard is part of the
> [Dev Lab](https://github.com/ViKram-3777/dev-lab)

Search any city (or use your location) and get current conditions, a 24-hour and 7-day forecast, air quality, safety alerts and practical advice: an **outdoor score**, the **best time to go out**, and **what to wear**.

Built with **Flask, SQLite and vanilla JavaScript (ES modules)** on top of the free [Open-Meteo](https://open-meteo.com/) APIs. No API key, no frontend framework, no build step.

## The problem it solves
Weather apps show numbers; people need decisions. ClimateBoard turns forecast and air-quality data into answers (is it pleasant outside, when's the best hour, do I need a jacket or an umbrella, is the air safe) and flags real hazards such as extreme heat, thunderstorms, strong gusts, high UV or unhealthy air.

## Screenshots
Captured from the built-in offline demo (`scripts/demo_offline.py`), which serves sample data in the exact shape of the real API. Different cities show different sample weather.

| Clear day | Rain | Alerts |
|---|---|---|
| ![Light](docs/screenshots/dashboard-light.png) | ![Rain](docs/screenshots/rain.png) | ![Alerts](docs/screenshots/alerts.png) |

| Dark mode | Mobile |
|---|---|
| ![Dark](docs/screenshots/dashboard-dark.png) | ![Mobile](docs/screenshots/mobile.png) |

## Features
- **Search with autocomplete** (accessible ARIA combobox: debounced, abortable, keyboard-navigable) and **"use my location"** via the browser Geolocation API
- **Current conditions** with a sky-themed hero (day/night, rain, snow, storm, fog…), humidity, wind and gusts, pressure, UV, cloud cover, precipitation, sunrise/sunset
- **Hourly strip + chart** (temperature and chance of rain) and a **7-day forecast** with temperature range bars
- **Air quality**: US AQI with colour scale, health advice, pollutant breakdown (PM2.5, PM10, NO₂, O₃, SO₂, CO) and a 24-hour trend
- **Insights**: 0-100 outdoor score, best daylight hour, clothing tip, and automatic alerts (heat, cold, storms, heavy rain/snow, gusts, UV, air quality, fog)
- **Saved locations** (up to 8) and last-viewed city remembered in `localStorage`; **°C/°F** toggle; dark/light theme; shareable URLs (`/?lat=18.52&lon=73.85&name=Pune`)
- **Resilient**: SQLite caching (10 min weather, 24 h place search), stale data served if the upstream is down, graceful degradation when air-quality data is unavailable, retry on error, auto-refresh every 10 minutes
- Responsive, keyboard accessible, respects reduced-motion; strict Content-Security-Policy because the browser only ever talks to your server
- 32 backend tests + an optional real-browser end-to-end script (23 checks)

## How it works
```
Browser ──► Flask (/api/search, /api/report) ──► SQLite cache ──► Open-Meteo (geocoding, forecast, air quality)
```
The server always requests **metric** data, caches one entry per ~1 km grid cell, builds insights from it, and converts to imperial only when sending the response. So one cache entry serves every unit preference and display name. All weather logic lives in pure functions (`app/weather.py`) with no network or database access, which keeps it easy to test.

## Tech stack
| Layer | Tools |
|---|---|
| Backend | Python 3.10+, Flask (app factory + blueprints), `requests`, SQLite |
| Frontend | HTML5, CSS3 (grid, custom properties, conic-gradient), JavaScript ES modules, Chart.js 4 (vendored), Geolocation API, `localStorage` |
| Data | Open-Meteo Geocoding, Forecast and Air-Quality APIs (free, no key) |
| Testing | pytest (fake upstream client), Playwright (optional E2E) |

## Project structure
```
climateboard/
├── app/
│   ├── __init__.py      # app factory, security headers (strict CSP)
│   ├── openmeteo.py     # upstream client: params, timeouts, error mapping
│   ├── weather.py       # pure logic: normalization, AQI/UV categories, insights, alerts, unit conversion
│   ├── service.py       # cache-aware orchestration, stale fallback
│   ├── api.py           # /api/search, /api/report, input validation, per-IP rate limit
│   ├── views.py, db.py, schema.sql
│   ├── templates/
│   └── static/
│       ├── css/style.css
│       └── js/          # main.js (controller) · dashboard.js · search.js · store.js · ui.js · theme.js
├── scripts/demo_offline.py   # run with built-in sample data (no internet needed)
├── tests/                    # unit/API tests + fixtures + optional e2e_browser.py
└── run.py, requirements*.txt, .env.example, .gitignore
```

## Getting started

Clone the Dev Lab repository:

```bash
git clone https://github.com/ViKram-3777/dev-lab.git
cd dev-lab/climateboard
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env  (no keys needed)
python run.py
```
Open http://127.0.0.1:5000. Want to try it without internet? `python scripts/demo_offline.py` serves sample data.

### Tests
```bash
pip install -r requirements-dev.txt
pytest                                   # 32 tests, no network needed
pip install playwright && playwright install chromium
python tests/e2e_browser.py              # optional: drives a real browser, 23 checks
python scripts/demo_offline.py    #Offline demo
```

## Configuration (`.env`)
| Variable | Purpose | Default |
|---|---|---|
| `CACHE_TTL_SECONDS` | How long a location's weather is reused | `600` |
| `RATE_LIMIT_PER_MINUTE` | Max API requests per visitor IP | `60` |

## API
| Endpoint | Description |
|---|---|
| `GET /api/search?q=pune` | Up to 6 matching places `{name, label, lat, lon, timezone…}` |
| `GET /api/report?lat=18.52&lon=73.85&units=metric\|imperial&name=Pune` | Full report: current, hourly (24), daily (7), air, insights, `meta` (`cached`, `stale`) |

Errors return `{"error": "..."}` with `400` (bad input), `429` (rate limited), or `502` (upstream problem).

## Notes
- **Data & license:** Open-Meteo is free for non-commercial use and requires attribution (CC BY 4.0); the footer credits it. For commercial use see their pricing.
- Alert thresholds and the outdoor score are friendly heuristics, **not** official warnings. Always follow your local meteorological service in severe weather.
- Behind a reverse proxy, make sure `request.remote_addr` is the real client IP, or the rate limiter will treat everyone as one visitor.

## Future improvements
- Weather radar / precipitation map, weekly AQI forecast
- Compare two cities side by side
- Installable PWA with offline last-known weather
- Push notifications for alerts on saved locations

## License
MIT
