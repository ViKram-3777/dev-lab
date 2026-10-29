# FileSense: Rule-Based File Organizer with Undo

Tame a messy Downloads folder. FileSense sorts files into folders using rules you control, **previews before it touches anything**, **never overwrites**, records every move in a journal so any run can be **undone**, can **watch a folder** and organize files as they arrive, finds **duplicate files**, and ships a **local web dashboard**.

Pure Python standard library for the engine and CLI; Flask is only needed for the optional dashboard.

## The problem it solves
Downloads and Desktop folders turn into thousands of unsorted files, and most "auto organizers" are scary: they move things you can't find again. FileSense is built around trust: every command is a dry run until you say `--apply`, nothing is ever overwritten or deleted, files that are still downloading are left alone, and every run can be reversed.

## Screenshots
| Dashboard | Preview before organizing |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Preview](docs/screenshots/folders-preview.png) |

| Run details with undo | Rules and tester | Dark mode | Mobile |
|---|---|---|---|
| ![Run](docs/screenshots/run-detail.png) | ![Rules](docs/screenshots/rules.png) | ![Dark](docs/screenshots/dashboard-dark.png) | ![Mobile](docs/screenshots/mobile-menu.png) |

## Features
**Engine and CLI**
- **Rules in TOML**: match on extension (including `tar.gz`), name glob, regex, min/max size and age; destinations are templates like `Images/{year}/{month_name}`; first match wins; `move` or `copy`
- **Safe by design**: preview is the default (`--apply` to act), never overwrites (renames `report (1).pdf` or skips), ignores in-progress downloads (`*.crdownload`, recently modified files), never follows symlinks, destination templates can't escape the target folder, strict config validation (a typo is an error, not silently ignored)
- **Undo**: every run is journaled in SQLite; `filesense undo` restores files, deletes only copies it made, refuses to overwrite anything that appeared since, and prunes folders it created
- **Watch mode**: polling watcher that only touches a file once it has stopped changing across two scans
- **Dedupe**: finds identical files by size then SHA-256 and moves extra copies into `_Duplicates` (nothing deleted, undoable)
- `check` command: "which rule would `invoice.pdf` match?" without any files

**Local dashboard** (`filesense web`)
- Dashboard with totals, files-by-rule and 14-day activity charts; run history with per-file detail and one-click undo; folder preview and "Organize" with confirmation; rule list and live rule tester
- Hardened because it can move files: acts only on folders named in the config (never a path from the browser), CSRF token on every POST, Host-header check against DNS rebinding, binds to `127.0.0.1`, strict CSP

54 automated tests plus an optional real-browser end-to-end script (20 checks).

## Install
Python 3.11+.
```bash
git clone https://github.com/<your-username>/filesense.git
cd filesense
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[web]"            # drop [web] if you only want the CLI
```

## Quick start
```bash
filesense init                              # writes a starter filesense.toml
filesense organize ~/Downloads              # SAFE PREVIEW: shows what would move
filesense organize ~/Downloads --apply      # do it (prints the run number)
filesense history                           # list runs
filesense undo                              # put the latest run back
filesense watch ~/Downloads                 # keep it organized automatically
filesense dedupe ~/Pictures --apply         # move duplicate copies to _Duplicates
filesense check "Invoice-March.pdf"         # which rule matches?
filesense web                               # dashboard at http://localhost:5000
```
Add `--target ~/Sorted` to put organized files somewhere else, `--recursive` to include sub-folders, `--conflict skip` to skip clashes instead of renaming.

## Configuration
`filesense init` writes a fully commented `filesense.toml`. Essentials:
```toml
[settings]
conflict = "rename"        # or "skip"; files are never overwritten
min_age_seconds = 10       # leave very recent files alone
ignore = ["*.tmp", "*.crdownload", ".*"]

[[folders]]                # used by the dashboard and `filesense watch --folder Downloads`
name = "Downloads"
source = "~/Downloads"
recursive = false

[[rules]]
name = "Invoices and receipts"
destination = "Documents/Invoices/{year}"
[rules.match]
extensions = ["pdf"]
name_regex = "(?i)(invoice|receipt|bill)"
```
Template placeholders: `{year} {month} {month_name} {day} {ext} {stem} {name}` (dates come from the file's modified time). Match options (all given must match): `extensions`, `name_glob`, `name_regex`, `min_size`, `max_size` (like `"500MB"`), `older_than_days`.

## How it works
```
config (TOML) --> planner (pure: files + rules -> Plan) --> executor (applies Plan) --> journal (SQLite) --> undo
                       ^                                          ^                         ^
                   watcher / CLI / web dashboard ---------------- all share the same engine and journal
```
Planning never writes to disk, which is what makes previews trustworthy and the engine easy to test (file times are injectable). The journal records source, destination, size and outcome per file; undo checks each file's state before moving it back.

## Project structure
```
filesense/
├── filesense/
│   ├── config.py      # TOML loading + strict validation
│   ├── rules.py       # matching + destination templates (pure)
│   ├── planner.py     # folder scan -> Plan (conflicts, ignores, symlinks)
│   ├── executor.py    # apply_plan / undo_run
│   ├── journal.py     # SQLite history + statistics
│   ├── dedupe.py, watcher.py, cli.py, defaults.py, util.py
│   └── web/           # Flask dashboard: app factory, templates, static (ES modules, Chart.js vendored)
├── tests/             # engine, CLI, web API, optional e2e_browser.py
└── pyproject.toml     # packaging, `filesense` console command
```

## Tests
```bash
pip install -e ".[dev]"
pytest                                         # 54 tests, no browser needed
pip install playwright && playwright install chromium
python tests/e2e_browser.py                    # optional: drives the dashboard in a real browser
```

## Safety notes
- Always preview first. `--apply` is required to change anything from the CLI.
- The dashboard has no login because it is meant for your own machine. Don't expose it to untrusted networks; if you bind to another address you must also pass `--allow-host NAME`.
- Journal location: `~/.filesense/journal.sqlite` (override with `--journal`, `FILESENSE_JOURNAL` or `[settings] journal`).

## Future improvements
- Native file-system events (`watchdog`) instead of polling, and a background service/launchd/systemd unit
- Content-aware rules (EXIF dates for photos, PDF titles), and a "learn from my folders" rule suggester
- Duplicate review screen in the dashboard; scheduled runs
- Packaging as a standalone executable

## License
MIT
