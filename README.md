# Dev Lab

Welcome to **Dev Lab**, a collection of software development and data analytics projects built to solve practical problems, strengthen engineering skills, and explore modern technologies.

This repository brings together independent projects covering full-stack development, backend engineering, API integration, database management, data analytics, and interactive dashboards.

Each project focuses on practical implementation, clean code organization, and real-world functionality.

## 📂 Projects

### 1. FinTrack — Personal Finance Dashboard

A full-stack personal finance management application that helps users track income and expenses, manage budgets, and understand their spending through interactive dashboards.

**Tech Stack:** Python, Flask, SQLite, HTML, CSS, JavaScript

**Key Features:**
- User registration and authentication
- Income and expense management
- Budget creation and tracking
- Interactive financial dashboard
- Transaction history and analytics
- Responsive user interface

[Explore FinTrack →](fintrack/)

---

### 2. DevPulse — GitHub Profile Analyzer

A GitHub profile analysis application that transforms public GitHub data into meaningful insights about developer activity, repositories, programming languages, and portfolio quality.

**Tech Stack:** Python, Flask, SQLite, GitHub REST API, JavaScript, Chart.js

**Key Features:**
- GitHub profile and repository analysis
- Programming language distribution
- Repository and activity analytics
- Portfolio health score with improvement suggestions
- Side-by-side GitHub profile comparison
- Interactive charts and visualizations
- API caching and rate limiting

[Explore DevPulse →](devpulse/)

---

### 3. JobTrail — Job Application Tracker

A full-stack job application tracking system that helps users organize their job search through a Kanban-style board, manage application progress, schedule follow-ups, and analyze their job-search performance.

**Tech Stack:** Python, Flask, SQLite, HTML, CSS, JavaScript ES Modules, Chart.js

**Key Features:**
- Kanban board with drag-and-drop application management
- Job application creation, editing, and deletion
- Follow-up reminders with snooze functionality
- Application status history and timeline
- Search, priority filters, and CSV export
- Hiring funnel and application analytics
- Secure authentication and user-specific data
- Responsive design with dark and light themes

[Explore JobTrail →](jobtrail/)

---

### 4. ClimateBoard — Weather & Air-Quality Dashboard

A responsive weather and environmental intelligence dashboard that provides real-time weather conditions, forecasts, air-quality insights, and weather alerts using the Open-Meteo APIs.

**Tech Stack:** Python, Flask, SQLite, HTML, CSS, JavaScript ES Modules, Chart.js, Open-Meteo API

**Key Features:**
- Current weather conditions and location-based weather search
- Location autocomplete and geolocation support
- Interactive 24-hour weather forecasts
- 7-day weather forecasts
- Air Quality Index (AQI) monitoring
- Outdoor activity suitability score
- Weather alerts and rain insights
- Interactive charts and visualizations
- Dark and light themes with user preferences
- Offline demo mode and cached data fallback
- Responsive interface for desktop and mobile devices

[Explore ClimateBoard →](climateboard/)

[View ClimateBoard Documentation →](climateboard/README.md)

---

### 5. FileSense — Rule-Based File Organizer

A Python-based file organization tool that automatically classifies files using configurable TOML rules, with a command-line interface and a local web dashboard for managing and monitoring file organization.

**Tech Stack:** Python, Flask, SQLite, TOML, HTML, CSS, JavaScript, pytest

**Key Features:**
- Rule-based file classification and organization
- Configurable TOML organization rules
- Safe preview mode before applying file operations
- CLI commands for organizing, watching, history, and undo
- Automatic folder monitoring with a watcher
- Duplicate file detection
- SQLite-based operation history and audit journal
- Undo support for previously executed organization runs
- Local web dashboard with folder previews and organization controls
- Dashboard rule tester and run history
- Collision-safe file handling to prevent overwriting existing files
- Automated tests and browser-based end-to-end validation

[Explore FileSense →](filesense/)

[View FileSense Documentation →](filesense/README.md)

---

### 6. CSV Insight Studio — CSV Profiling & Data Visualization

A full-stack data exploration application that lets users upload CSV files and instantly discover data quality issues, column statistics, correlations, and interactive visualizations without writing code.

**Tech Stack:** Python, Flask, pandas, NumPy, SQLite, HTML, CSS, JavaScript ES Modules, Chart.js

**Key Features:**
- CSV upload with automatic delimiter and encoding detection
- Intelligent column type inference and data profiling
- Data quality score with actionable findings
- Missing-value, duplicate, and outlier detection
- Statistical summaries and column-level analysis
- Pearson correlation analysis
- Interactive chart builder with multiple chart types
- Filtering, sorting, searching, and paginated data exploration
- Export charts, cleaned CSV data, and profile reports
- Session-private datasets and automatic data expiry
- Responsive interface with dark and light themes
- Automated Python tests and browser-based validation

[Explore CSV Insight Studio →](csv-insight-studio/)

[View CSV Insight Studio Documentation →](csv-insight-studio/README.md)

---

## 🛠️ Technologies & Tools

| Category | Technologies |
|---|---|
| Programming Languages | Python, JavaScript, SQL |
| Backend Development | Flask, REST APIs |
| Frontend Development | HTML5, CSS3, JavaScript ES Modules |
| Databases | SQLite |
| Data Analysis | pandas | NumPy |
| Data Visualization | Chart.js | Interactive Charts |
| API Integration | GitHub REST API, Open-Meteo API |
| Configuration | TOML |
| Testing | pytest, Browser E2E Testing |
| Development Tools | Git, GitHub, VS Code |

## 📁 Repository Structure

```text
dev-lab/
│
├── fintrack/
│   ├── app/
│   ├── docs/
│   ├── scripts/
│   ├── tests/
│   ├── README.md
│   └── requirements.txt
│
├── devpulse/
│   ├── app/
│   ├── docs/
│   ├── tests/
│   ├── README.md
│   └── requirements.txt
│
├── jobtrail/
│   ├── app/
│   ├── docs/
│   ├── scripts/
│   ├── tests/
│   ├── README.md
│   └── requirements.txt
│
├── climateboard/
│   ├── app/
│   ├── docs/
│   ├── scripts/
│   ├── tests/
│   ├── README.md
│   ├── requirements.txt
│   └── requirements-dev.txt
│
├── filesense/
│   ├── filesense/
│   ├── tests/
│   ├── docs/
│   ├── README.md
│   ├── pyproject.toml
│   └── LICENSE
│
├── csv-insight-studio/
│   ├── app/
│   ├── docs/
│   ├── tests/
│   ├── README.md
│   ├── requirements.txt
│   └── requirements-dev.txt
│
└── README.md
```

Each project has its own README containing its overview, features, installation instructions, technologies, and screenshots.

## 🎯 Purpose

The goal of Dev Lab is to:

- Build practical applications that solve real-world problems.
- Apply software engineering concepts through hands-on development.
- Explore backend development, APIs, databases, and frontend technologies.
- Strengthen problem-solving, debugging, and testing skills.
- Continuously expand a portfolio of software and analytics projects.

## 🚀 Ongoing Development

This repository is continuously evolving. New projects, features, improvements, and experiments will be added over time.

---

**Built with curiosity, consistency, and a passion for software development.**