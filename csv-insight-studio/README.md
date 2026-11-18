# CSV Insight Studio

Upload any CSV and get an instant, honest picture of it: automatic **profiling**, **data-quality findings**, **correlations**, suggested charts and an interactive **chart builder**, without writing a line of code.

Built with **Flask, pandas and vanilla JavaScript** (Chart.js for drawing). Your file stays on the server you run it on, private to your browser session.

## The problem it solves
Opening an unfamiliar CSV in a spreadsheet tells you very little: Are there duplicates? Which columns are mostly empty? Is that "date" column really dates? Which numbers move together? CSV Insight Studio answers those questions in seconds and lets you explore the rest by clicking, not coding.

## Screenshots
| Overview: profile, findings, suggested charts | Explore: chart builder |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Explore](docs/screenshots/explore-line.png) |

| Columns | Correlations |
|---|---|
| ![Columns](docs/screenshots/columns.png) | ![Correlations](docs/screenshots/correlations.png) |

| Data table | Dark mode | Mobile | Upload |
|---|---|---|---|
| ![Data](docs/screenshots/data.png) | ![Dark](docs/screenshots/overview-dark.png) | ![Mobile](docs/screenshots/mobile.png) | ![Home](docs/screenshots/home.png) |

(Screenshots use the built-in sample dataset: 2,400 retail orders with planted problems: duplicates, an almost-empty column, outliers and stray whitespace.)

## Features
- **Robust upload**: drag & drop, delimiter detection (`, ; tab |`), encoding detection (UTF-8/BOM, Windows-1252, Latin-1), quoted multi-line fields, malformed lines skipped *and counted*, clear errors for empty/binary/oversized files
- **Smart type detection**: numbers (even `$1,200.50`), dates (ISO, `15/03/2024` vs `03/04/2024` day-first detection, `Mar 15, 2024`), booleans (`Yes/No` kept as written), identifiers, categories, free text. Leading-zero codes such as ZIP codes stay text
- **Profile**: per-column statistics (min / median / mean / max / std, quartiles, outliers via 1.5×IQR, mini histograms, top values, date ranges, missing %)
- **Data-quality findings** with a transparent 0-100 score: duplicate rows, mostly-empty and constant columns, possible outliers, mixed types ("mostly numbers but 3 values aren't"), unexpected negatives (e.g. in `price`), whitespace, skipped lines
- **Correlation heatmap** (Pearson) with strongest relationships; click any cell for the scatter plot
- **Explore**: bar, line, scatter, histogram and pie charts; aggregations (count, sum, mean, median, min, max); split/colour by a category; top-N and sorting; date grouping by day/week/month/quarter/year (gaps shown honestly); up to 5 row filters; download the chart as **PNG** or its data as **CSV**
- **Data table** with server-side paging, sorting and search
- **Downloads**: cleaned CSV, CSV without duplicates, profile as JSON
- Dark/light theme, responsive, keyboard accessible; 83 automated tests plus a real-browser end-to-end script (31 checks)

## Tech stack
| Layer | Tools |
|---|---|
| Backend | Python 3.10+, Flask (app factory + blueprints), pandas, NumPy, SQLite (metadata) |
| Frontend | HTML5, CSS3, JavaScript ES modules (no framework), Chart.js 4 (vendored) |
| Testing | pytest (tested on pandas 3.0 and 2.2); Playwright for the optional browser test |

## Getting started
```bash
git clone https://github.com/<your-username>/csv-insight-studio.git
cd csv-insight-studio
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```
Open http://127.0.0.1:5000, drop in a CSV, or click **Try the sample sales dataset**.

```bash
pip install -r requirements-dev.txt && pytest          # 83 tests, no browser needed
pip install playwright && playwright install chromium
python tests/e2e_browser.py                            # optional: 31 real-browser checks
```

## Configuration (environment variables or `.env`; all optional)
| Variable | Purpose | Default |
|---|---|---|
| `MAX_UPLOAD_MB` | Largest accepted file | `10` |
| `MAX_ROWS` / `MAX_COLUMNS` | Analysis limits | `200000` / `200` |
| `DATASET_TTL_HOURS` | Uploaded data is deleted after this long | `72` |
| `MAX_DATASETS_PER_USER` | Oldest datasets are dropped beyond this | `10` |
| `SECRET_KEY` | Signs the session cookie (generated and saved in `instance/` if unset) | auto |

Performance reference: an 11 MB / 160,000-row file is parsed, typed and profiled in about 3-4 seconds.

## How it works
```
upload -> decode + sniff delimiter -> csv rows (bad lines counted) -> all-text DataFrame
       -> per-column type & role inference -> profile + findings + correlations + suggestions (stored as JSON)
       -> cleaned CSV on disk (types restored exactly on reload)
Explore:  chart spec (JSON) -> validate -> filter -> pandas groupby/aggregate -> Chart.js payload
```
Design choices worth knowing:
- Files are read as **text first** and converted deliberately, so the app decides what counts as a number or a date and can report what *couldn't* be converted instead of silently dropping it
- pandas' own tokenizer silently truncates over-long rows; this project tokenises with the `csv` module so every row is checked explicitly
- Chart building is a **server-side, validated spec → data** pipeline (`app/charts.py`), which is easy to test and keeps the browser thin

## Project structure
```
csv-insight-studio/
├── app/
│   ├── ingest.py     # decoding, delimiter detection, parsing, type/role inference
│   ├── profile.py    # statistics, findings, quality score, correlations, chart suggestions
│   ├── charts.py     # chart spec validation, filters, aggregation -> Chart.js payloads
│   ├── tables.py     # server-side paging / sorting / search
│   ├── store.py      # per-session dataset storage, LRU frame cache, expiry
│   ├── api.py, views.py, db.py, sample.py, util.py, schema.sql
│   ├── templates/
│   └── static/       # css/style.css, js/ (workspace + one module per tab), vendored Chart.js
├── tests/            # engine, API and optional e2e_browser.py
└── run.py, requirements*.txt, .env.example
```

## API
| Endpoint | Description |
|---|---|
| `POST /api/datasets` | Upload (multipart `file`); `POST /api/datasets/sample` creates the demo dataset |
| `GET /api/datasets`, `GET /api/datasets/<id>`, `DELETE /api/datasets/<id>` | List, profile, delete |
| `POST /api/datasets/<id>/chart` | Body: chart spec -> Chart.js-ready data |
| `GET /api/datasets/<id>/rows?page&page_size&sort&dir&q` | Paged table |
| `GET /api/datasets/<id>/download[?drop_duplicates=1]`, `.../profile.json` | Downloads |

## Security & privacy notes
- Datasets are tied to an unguessable per-browser session id; other visitors get a 404, never a list
- CSRF token on every state-changing request; strict Content-Security-Policy; DOM built without `innerHTML`
- Upload limits (size, rows, columns, extension), per-IP upload rate limit, dataset ids validated before touching the filesystem, automatic expiry of old data
- Exported CSVs neutralise spreadsheet **formula injection** (`=`, `+`, `-`, `@` prefixes)
- There are no user accounts: it is a single-tenant tool. Put real authentication in front of it before exposing it publicly

## Limitations
- Analyses in memory: very large files (hundreds of MB) need a different approach (chunked reading, DuckDB)
- Correlations are Pearson only; numeric columns shown are capped at 12
- Date parsing assumes month-first unless a value proves day-first

## Future improvements
- Column cleaning actions (fill, rename, change type) with an undo stack
- Excel/JSON/Parquet import; DuckDB for larger-than-memory files
- Save and share chart dashboards; PDF/HTML report export
- Outlier detection beyond IQR; categorical associations (Cramér's V)

## License
MIT
