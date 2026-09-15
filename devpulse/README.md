# DevPulse — GitHub Profile Analyzer

Enter any GitHub username and get a visual breakdown of their work: language mix, activity, top repositories, and a transparent **portfolio health score** with concrete suggestions. A compare mode puts two developers side by side.

Built with **Flask, SQLite and vanilla JavaScript** on top of the public GitHub REST API.

## The problem it solves

Recruiters skim GitHub profiles in seconds, and developers rarely know how theirs looks from the outside. DevPulse turns a raw profile into a readable report and tells you what to fix: missing descriptions, topics, licenses, stale projects, an incomplete profile.

## Screenshots

| **Analysis Dashboard** | **Additional Analysis View** |
|---|---|
| ![Analysis](docs/screenshots/analyze.png) | ![Additional Analysis](docs/screenshots/analyze1.png) |

| **Profile Comparison** | **Dark Mode / Mobile** |
|---|---|
| ![Compare](docs/screenshots/compare.png) | ![Dark Mode Mobile](docs/screenshots/dark-mobile.png) |


## Features

* Profile summary, key stats and a **0-100 health score** with a six-part weighted breakdown and improvement tips
* Charts: languages, repositories created per year, commits (last 30 days), activity mix
* Top repositories with topics, language, stars and forks
* **Compare mode**: metric table with winners highlighted, health radar chart, shared languages
* Shareable URLs (`/?u=torvalds`, `/compare?a=x\&b=y`)
* **SQLite caching** (default 15 min) to respect GitHub's rate limits; stale data is served if GitHub rate-limits you
* Per-IP request limiting, strict input validation, friendly error messages (not found, rate limit, network)
* Recently analyzed users, dark/light theme, responsive layout, keyboard accessible
* 17 automated tests (analysis logic, GitHub client, API, caching, rate limiting)

## How the health score works

|Dimension|Weight|
|-|-|
|Profile completeness (name, bio, location, website or company)|25|
|Recently active repos (pushed in the last 6 months)|25|
|Repos with descriptions|15|
|Repos with topics|15|
|Repos with a license|10|
|Community impact (stars, capped at 50)|10|

Only original repositories count (forks are excluded). It is a heuristic for portfolio polish, not a measure of skill.

## Tech stack

|Layer|Tools|
|-|-|
|Backend|Python 3.10+, Flask (app factory + blueprints), `requests`, SQLite|
|Frontend|HTML5, CSS3 (custom properties, grid, conic-gradient ring), modern JavaScript, Chart.js 4 (vendored)|
|Testing|pytest with a fake GitHub client/session (no network needed)|

## Project structure

```
devpulse/
├── app/
│   ├── \_\_init\_\_.py     # app factory, error handlers, security headers
│   ├── github.py       # GitHub API client: pagination, error mapping, optional token
│   ├── analyze.py      # pure functions: raw payloads -> analytics + health score
│   ├── service.py      # cache-aware orchestration + search history
│   ├── api.py          # GET /api/profile/<username> + per-IP limiter
│   ├── views.py        # HTML pages
│   ├── db.py, schema.sql
│   ├── templates/      # base, index, compare, error
│   └── static/         # css/style.css, js/app.js, js/theme.js, vendor/chart.umd.js
├── tests/
├── run.py
├── requirements.txt / requirements-dev.txt
└── .env.example / .gitignore
```

## Getting started

```bash
git clone https://github.com/<your-username>/devpulse.git
cd devpulse
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python run.py
```

Open http://127.0.0.1:5000 and try a username.

### GitHub token (recommended)

Without a token GitHub allows **60 requests/hour per IP**, and each new profile uses 2-6 requests. Create a token at https://github.com/settings/tokens (no scopes needed for public data), put it in `.env` as `GITHUB\_TOKEN=...`, and the limit rises to 5,000/hour. The token is only ever read from the environment.

### Run the tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Configuration (`.env`)

|Variable|Purpose|Default|
|-|-|-|
|`GITHUB\_TOKEN`|Optional API token|none|
|`CACHE\_TTL\_SECONDS`|How long an analysis is reused|`900`|
|`RATE\_LIMIT\_PER\_MINUTE`|Max analyses per visitor IP|`20`|

## API

`GET /api/profile/<username>` returns profile, stats, languages, top repos, activity, health, and `meta` (`cached`, `stale`, `fetched\_at`).
Errors return `{"error": "...", "retry\_after": seconds?}` with status `400` (invalid name), `404` (user not found), `429` (rate limited), or `502` (GitHub unreachable).

## Security notes

Usernames validated against GitHub's rules before any request; user-controlled links are limited to http(s); DOM built with `textContent` (no `innerHTML`); strict Content-Security-Policy (avatars allowed only from `avatars.githubusercontent.com`); no secrets in code. If deployed behind a reverse proxy, configure it so `request.remote\_addr` is the real client IP.

## Future improvements

* Language breakdown by bytes (per-repo language API calls, cached)
* Contribution heatmap via the GraphQL API
* Shared cache (Redis) and Gunicorn deployment guide
* Export a profile report as PDF

## License

MIT

