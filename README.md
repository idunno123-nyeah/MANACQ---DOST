# RetailAI DSS

**AI-Based Sales Pattern Analysis & Inventory Replenishment Decision Support System**

A decision support system built for **Small Retail Enterprises** (sari-sari stores and mini-groceries) aligned with the DOST ICT R&D Proposal (*CHMSU–Talisay CCS • Victorias City Pilot*).

---

## Repository Structure

```text
.
├── retailai_dss/          # Full-stack Django web application (recommended)
│   ├── config/            # Django settings, URLs, WSGI/ASGI
│   ├── dss/               # Models, views, forms, services (analytics, backtest, CSV, i18n)
│   ├── templates/         # Responsive UI templates (Tailwind CSS + Chart.js)
│   ├── manage.py
│   ├── requirements.txt
│   └── .env.example
├── index.html             # Standalone browser-only prototype (HTML/CSS/JS + localStorage)
├── styles.css
└── app.js
```

---

## Key Features

- **Sales Data Management:** Daily sales tally, sale voiding, sample CSV template download, historical CSV import (with duplicate-file hash detection), and CSV export.
- **Interpretable AI Analytics Engine** (`retailai_dss/dss/services/analytics.py`, `backtest.py`):
  - Moving-average demand estimation (3 / 7 / 14 / 30-day windows)
  - Demand-trend detection (*Rising*, *Stable*, *Declining*)
  - Dynamic ABC / Pareto revenue classification (Tier A, B, C)
  - Dynamic safety stock and reorder point calculation: `ROP = ceil((MA × Lead Time) + Safety Stock)`
  - Rolling 30-day holdout accuracy backtesting (MAE, WAPE, ROP lead-time coverage)
- **Inventory & Replenishment Workflow:** Real-time stock tracking, inline price updates, low-stock notifications, AI replenishment inspection, supplier management, printable purchase orders, and delivery discrepancy reports.
- **Role-Based Access & Localization:** Separate Owner/Manager and Store Staff roles, plus language switching (`set-language`).

---

## Quick Start — Full-Stack Django App (`retailai_dss/`)

### Prerequisites
- Python 3.11+ (tested on Python 3.14)

### 1. Clone & Set Up Virtual Environment (Windows PowerShell)
```powershell
git clone https://github.com/idunno123-nyeah/MANACQ---DOST.git
cd MANACQ---DOST\retailai_dss

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

*(Optional)* Copy `.env.example` to `.env` if you want to customize `DJANGO_SECRET_KEY` or switch from SQLite to PostgreSQL.

### 2. Migrate, Seed Demo Data, & Run
```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_store
.\.venv\Scripts\python.exe manage.py runserver
```

Open **http://127.0.0.1:8000/** in your browser.

### Demo Login Accounts
| Role | Username | Password | Permissions |
| :--- | :--- | :--- | :--- |
| **Business Owner / Manager** | `owner` | `owner1234` | Full access (analytics, inventory, replenishment, suppliers, settings) |
| **Authorized Store Staff** | `staff` | `staff1234` | Sales tally, CSV import, low-stock alerts |

### Run Automated Tests
```powershell
.\.venv\Scripts\python.exe manage.py test dss
```

---

## Quick Start — Standalone Browser Prototype

If you want to preview the front-end-only prototype without Python or a server, open `index.html` directly in any modern browser. Demo credentials are pre-filled and changes persist locally in `localStorage`.
