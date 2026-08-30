# FinTrack — Personal Finance Dashboard

A full-stack expense tracker with budgets and analytics, built with **Flask, SQLite and vanilla JavaScript** (no frontend framework). Log income and spending, set monthly category budgets, and see where your money goes through interactive charts, in a responsive dark/light UI.

## The problem it solves
Most people only discover overspending at month-end. FinTrack makes the picture visible as it happens: income vs expenses over six months, spending by category, and live budget progress that turns amber at 80% and red when exceeded.

## Screenshots

### Dashboard

| Dashboard (Light) | Dashboard (Dark) |
|---|---|
| ![Dashboard Light](docs/screenshots/dashboard-light.png) | ![Dashboard Dark](docs/screenshots/dashboard-dark.png) |

### Application Features

| Transactions | Budgets |
|---|---|
| ![Transactions](docs/screenshots/Transactions.png) | ![Budgets](docs/screenshots/Budget.png) |

### Mobile View

![Mobile Dashboard](docs/screenshots/mobile.png)

### Authentication

![Login](docs/screenshots/Log-in.png)

## Features
- Secure sign-up/login (hashed passwords, CSRF protection, session fixation protection)
- Add, edit, delete, search and filter transactions (month, type, text)
- Dashboard: income, expenses, balance, savings rate, 6-month trend, category doughnut
- Monthly budgets per category with colour-coded progress bars
- CSV export (with spreadsheet formula-injection protection)
- Dark/light theme (remembers choice, respects system setting), responsive from phone to desktop, keyboard-accessible
- Client and server validation with clear field-level errors
- 17 automated tests (auth, CRUD, validation, analytics, data isolation, CSRF)

## Tech stack
| Layer | Tools |
|---|---|
| Backend | Python 3.10+, Flask (app factory + blueprints), SQLite (`sqlite3`, parameterised queries) |
| Frontend | HTML5, CSS3 (custom properties, grid, `<dialog>`), modern JavaScript (ES2020), Chart.js 4 (vendored) |
| Testing | pytest + Flask test client |

## Project structure
```
fintrack/
├── app/
│   ├── __init__.py        # application factory, error handlers, security headers
│   ├── db.py              # per-request SQLite connection, schema init
│   ├── auth.py            # register/login/logout, CSRF check, login_required
│   ├── views.py           # HTML pages
│   ├── api.py             # JSON API: transactions, budgets, summary, CSV export
│   ├── schema.sql
│   ├── templates/         # Jinja templates (base shell + pages)
│   └── static/
│       ├── css/style.css  # design tokens, themes, responsive layout
│       ├── js/app.js      # UI logic; js/theme.js prevents theme flash
│       └── vendor/        # Chart.js (MIT, bundled so the app works offline)
├── scripts/seed_demo.py   # optional demo data
├── tests/test_app.py
├── run.py
├── requirements.txt / requirements-dev.txt
└── .env.example / .gitignore
```

## Getting started
```bash
git clone https://github.com/<your-username>/fintrack.git
cd fintrack
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# put a random key in SECRET_KEY:  python -c "import secrets; print(secrets.token_hex(32))"
python run.py
```
Open http://127.0.0.1:5000 and create an account. The database (`instance/fintrack.sqlite`) is created automatically.

### Demo data
```bash
python scripts/seed_demo.py --username demo     # prompts for a password
```
Adds six months of sample transactions and budgets — ideal for taking screenshots.

### Run the tests
```bash
pip install -r requirements-dev.txt
pytest
```

## Configuration (`.env`)
| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Signs session cookies. Set it, or sessions reset on every restart. | random per start |
| `CURRENCY` / `LOCALE` | Display currency and formatting | `INR` / `en-IN` |
| `SESSION_COOKIE_SECURE` | Set to `1` behind HTTPS | `0` |

## API overview
All endpoints need a logged-in session; write requests need the `X-CSRF-Token` header.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/transactions?month=YYYY-MM\|all&type=&q=` | List (max 500) |
| POST | `/api/transactions` | Create (`422` with `fields` on validation errors) |
| PUT / DELETE | `/api/transactions/<id>` | Update / delete own transaction |
| POST | `/api/budgets` | Create or update a category limit |
| DELETE | `/api/budgets/<id>` | Remove a budget |
| GET | `/api/summary?month=YYYY-MM` | Totals, categories, 6-month trend, budget progress |
| GET | `/api/export.csv?month=YYYY-MM\|all` | CSV download |

## Security notes
Passwords hashed with Werkzeug; all SQL parameterised; CSRF token on every state-changing request; DOM built with `textContent` (no `innerHTML`); strict Content-Security-Policy (no inline scripts); ownership checked on every row access.

## Future improvements
- Store money as integer minor units; recurring transactions
- Login rate limiting and password reset by email
- Import bank statements (CSV), multi-currency support
- Docker image + deployment guide (Gunicorn behind HTTPS)

## License
MIT — free to use for learning and portfolios.
