# RetailAI DSS — AI-Based Sales Pattern Analysis & Inventory Replenishment Decision Support System

A single-store full-stack Django web application built for **Small Retail Enterprises** (sari-sari stores and mini-groceries) aligned with the DOST ICT R&D Proposal (*CHMSU–Talisay CCS • Victorias City Pilot*).

## Tech Stack
- **Backend:** Python + Django 6 (SQLite for local dev, PostgreSQL-ready via `.env`)
- **AI Analytics Engine:** Interpretable Python statistical services (`dss/services/analytics.py`, `dss/services/backtest.py`)
  - Moving-Average Demand Estimation (3 / 7 / 14 / 30 days)
  - Demand-Trend Detection (Rising / Stable / Declining)
  - Dynamic ABC / Pareto Revenue Classification (Tier A, B, C)
  - Dynamic Safety Stock & Reorder Point (`ROP = ceil((MA × Lead Time) + Safety Stock)`)
  - Phase 3 Rolling 30-Day Holdout Accuracy Backtesting (MAE, WAPE, ROP Lead-Time Coverage)
- **Frontend:** Tailwind CSS + Chart.js + Responsive SaaS Templates

## Quick Start (Windows PowerShell)
```powershell
cd c:\Users\jtpin\DOST\retailai_dss
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_store
.\.venv\Scripts\python.exe manage.py runserver
```

Then open **http://127.0.0.1:8000/** in your browser.

### Demo Authorized Personnel Accounts
- **Business Owner / Manager (Full Access):** `owner` / `owner1234`
- **Authorized Store Staff (Sales Tally, CSV Import, Alerts):** `staff` / `staff1234`

## Run Automated Tests
```powershell
.\.venv\Scripts\python.exe manage.py test dss
```
