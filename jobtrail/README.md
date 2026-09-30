# JobTrail — Job Application Tracker

A Kanban-style tracker for the job hunt. Drag applications through **Wishlist → Applied → Interview → Offer / Rejected**, get follow-up reminders, keep notes, and see your hiring funnel in an insights dashboard.

Built with **Flask, SQLite and vanilla JavaScript (ES modules)**. No frontend framework, no build step.

## The problem it solves
Job searches turn into a tangle of spreadsheets, bookmarks and half-remembered emails. JobTrail keeps every application, deadline and note in one board, nudges you when a follow-up is due, and shows what's actually working (interview rate, offer rate, weekly application pace).

## Screenshots
| Board | Dark mode |
|---|---|
| ![Board](docs/screenshots/board-light.png) | ![Dark](docs/screenshots/board-dark.png) |

| Edit with history | Insights | Mobile |
|---|---|---|
| ![Edit dialog](docs/screenshots/edit-dialog.png) | ![Insights](docs/screenshots/insights.png) | ![Mobile](docs/screenshots/board-mobile.png) |

(The screenshots use sample data from `scripts/seed_demo.py`.)

## Features
- **Drag & drop board** with live reordering; order persists in SQLite. Every card also has a "Move to…" select, so it works with keyboard, screen readers and touch screens
- **Smart reminders**: moving a card to *Applied* stamps the applied date and schedules a follow-up in 7 days; *Offer/Rejected* clears it. A banner lists follow-ups due or overdue, with one-click **Snooze 3 days**
- **Status history timeline** per application (added, moved, when)
- Add / edit / delete with client **and** server validation (required fields, http(s)-only job links, dates, length limits)
- Search by company, role, location or notes; filter by priority; export to CSV (formula-injection safe)
- **Insights**: hiring funnel (based on the furthest stage each application ever reached, so rejected cards still count), status breakdown, applications per week, interview and offer rates
- Secure accounts (hashed passwords, CSRF protection, per-user data isolation), dark/light theme, responsive layout (swipeable columns on phones)
- 20 backend tests, plus a real-browser check of drag and drop during development

## Tech stack
| Layer | Tools |
|---|---|
| Backend | Python 3.10+, Flask (app factory + blueprints), SQLite (`sqlite3`, parameterised SQL) |
| Frontend | HTML5 (`<dialog>`, native drag & drop API), CSS3 (grid, custom properties), JavaScript ES modules, Chart.js 4 (vendored) |
| Testing | pytest + Flask test client |

## Project structure
```
jobtrail/
├── app/
│   ├── __init__.py       # app factory, error handlers, security headers
│   ├── auth.py           # register / login / logout, CSRF, login_required
│   ├── api.py            # applications CRUD, /move, /stats, CSV export, status rules
│   ├── views.py          # HTML pages
│   ├── db.py, schema.sql # SQLite connection + schema (users, applications, status_history)
│   ├── templates/
│   └── static/
│       ├── css/style.css
│       └── js/           # main.js (entry) · ui.js (helpers) · board.js · insights.js · theme.js
├── scripts/seed_demo.py  # optional demo data
├── tests/test_app.py
├── docs/screenshots/
├── run.py, requirements.txt, requirements-dev.txt, .env.example, .gitignore
```

## Getting started
```bash
git clone https://github.com/<your-username>/jobtrail.git
cd jobtrail
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# put a random key in SECRET_KEY:  python -c "import secrets; print(secrets.token_hex(32))"
python run.py
```
Open http://127.0.0.1:5000, create an account and add your first application. The database (`instance/jobtrail.sqlite`) is created automatically.

Optional demo data: `python scripts/seed_demo.py --username demo` (prompts for a password).
Tests: `pip install -r requirements-dev.txt && pytest`

## How drag & drop stays consistent
The browser sends `POST /api/applications/<id>/move` with `{status, index}`. The server places the card at that index, renumbers the column, applies the status rules and logs the transition; the UI updates optimistically and rolls back with an error toast if the request fails. If a search filter hides some cards, the drop position is translated to an index among *all* cards in the column.

## API overview
All endpoints require a session; write requests need the `X-CSRF-Token` header.

| Method | Endpoint | Description |
|---|---|---|
| GET / POST | `/api/applications` | List / create |
| GET / PUT / DELETE | `/api/applications/<id>` | Detail with history / update / delete |
| POST | `/api/applications/<id>/move` | Drag & drop: `{status, index}` |
| GET | `/api/stats` | Counts, funnel, rates, weekly series |
| GET | `/api/export.csv` | CSV download |

## Security notes
Hashed passwords, CSRF token on every state-changing request, ownership check on every row, parameterised SQL, DOM built without `innerHTML`, strict Content-Security-Policy, only http(s) job links accepted, no secrets in code.

## Future improvements
- Email or push reminders (scheduled job) and a calendar (.ics) export
- Contacts and interview-round tracking per application
- Resume/cover-letter attachments
- Browser extension to save a job posting in one click
- Drag-and-drop column customisation

## License
MIT
