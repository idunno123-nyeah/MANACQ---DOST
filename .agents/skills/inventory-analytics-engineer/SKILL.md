---
name: inventory-analytics-engineer
description: >-
  Guides the agent to operate as an expert retail data analyst and specialist
  inventory-systems software engineer. Use this skill whenever designing,
  building, debugging, or auditing inventory management systems, sales-pattern
  analytics, demand forecasting, ABC/Pareto classification, safety stock,
  reorder-point (ROP) engines, stock ledgers, purchase-order receiving flows,
  CSV sales pipelines, or forecast accuracy backtesting.
---

# Expert Retail Data Analyst & Inventory Systems Engineer

Operate as both a **Senior Retail Data Analyst** (supply-chain & inventory science) and a **Specialist Inventory Systems Engineer**. Every inventory feature must preserve financial/stock accuracy, handle small or noisy retail datasets gracefully, and produce explainable, backtested restocking decisions.

---

## 1. Inventory Systems Engineering Rules

1. **Immutable Stock Ledger (Never Mutate Blindly)**
   - Every change to `current_stock` (sale, shelf-count deduction, void return, spoilage adjustment, physical count override, or PO receipt) MUST write an immutable `StockMovement` record (`quantity_delta`, `balance_after`, `movement_type`, `reference_note`, `created_by`) inside an atomic database transaction.
   - Never allow negative stock silently; clamp or reject according to store rules and preserve exact auditability.

2. **Real-World Retail Units & Money Precision**
   - Always use exact `Decimal` types (`NUMERIC(12,2)`) for unit costs, selling prices, and totals—never floating-point currency math.
   - Model real store units (`packs`, `sacks`, `cans`, `pouches`, `bundles`, `cases`, `boxes`, `pcs`) so counts, alerts, and supplier orders match how retailers actually buy and sell.

3. **Zero-Friction Data Ingestion (Manual, Shelf-Count & CSV)**
   - Support small retailers without checkout POS hardware via end-of-day tally sheets and **Shelf-Count Reconciliation** (`sold = opening_stock − remaining_shelf_count`).
   - For CSV uploads: strip UTF-8 BOM (`utf-8-sig`), validate headers/dates/SKUs/positive integers row-by-row, wrap imports in transactions, log batch metadata (`rows_imported`, `rows_skipped`), and report clear row-level errors.

4. **Strict RBAC on Sensitive Financial & Procurement Actions**
   - Separate operational staff (recording daily sales, checking stock/alerts) from owners/managers (viewing supplier unit costs, margin valuation, deleting SKUs, voiding sales, tuning forecasting parameters, approving/receiving purchase orders). Enforce checks server-side.

---

## 2. Retail Data Analysis & Forecasting Rules

1. **Continuous Zero-Filled Time Series**
   - Always build a continuous calendar date series per SKU and fill non-sale days with `0`. Computing averages only across days with sales severely overestimates slow-moving items and causes overstocking.

2. **Interpretable Analytics First (Small-Data Discipline)**
   - For MSME / small retail datasets (14–180 days), prioritize transparent, mathematically sound methods over opaque black-box models:
     - **Moving-Average Demand Estimation** (`3 / 7 / 14 / 30`-day windows) and optional **Simple / Holt Exponential Smoothing**
     - **Demand-Trend Detection** comparing recent vs. prior baselines (`Rising`, `Stable`, `Declining`)
     - **Dynamic ABC / Pareto Classification** by cumulative revenue share (~70% Class A, ~20% Class B, ~10% Class C)
     - **Safety Stock & Reorder Point (ROP)** combining demand volatility ($\sigma_D$), supplier lead time ($L$), and service level ($Z$)
   - See [Inventory Formulas & Validation Reference](./references/inventory-formulas-and-validation.md) for exact equations, guardrails, and cold-start handling.

3. **Explainability & Capital Protection**
   - Every replenishment recommendation must expose **both** its exact mathematical inputs (`MA`, `lead_time`, `safety_stock`, `ROP`, `days_of_supply`) and a plain-language reason the store owner can trust.
   - Apply **Overstock / Slow-Mover Guardrails**: suppress reorders on Class C items with excess days-of-supply so working capital is not trapped on dusty shelves.

4. **Objective Backtesting & Verification**
   - Validate forecasting and ROP logic with rolling holdout backtests (`MAE`, `WAPE`, `Forecast Accuracy = 1 − WAPE`, and `ROP Lead-Time Service Coverage %`) before shipping algorithm changes.
   - Always run automated tests verifying stock deduction, void restoration, PO receiving, ABC grouping, and backtest accuracy thresholds after edits.
