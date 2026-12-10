# Inventory Formulas, Edge Cases & Validation Reference

Reference equations and edge-case rules for retail inventory analytics engines.

## 1. Core Equations

- **Moving-Average Daily Demand** (window $w$ days):
  $$\text{MA}_w = \frac{1}{w} \sum_{t=T-w+1}^{T} D_t$$
- **Demand Trend Velocity**:
  $$\text{Trend\%} = \frac{\text{MA}_{\text{recent}} - \text{MA}_{\text{prior}}}{\max(\text{MA}_{\text{prior}}, 0.1)} \times 100$$
  - Rising: $> +8\%$ (trend factor `1.15`)
  - Stable: $-8\%$ to $+8\%$ (trend factor `1.00`)
  - Declining: $< -8\%$ (trend factor `0.85`)
- **ABC / Pareto Classification**:
  - Sort active SKUs descending by 30-day revenue $R_i$.
  - Cumulative share `< 70%` → **Class A** (Fast-Moving Essentials)
  - Cumulative share `< 90%` → **Class B** (Moderate Movers)
  - Remainder → **Class C** (Slow-Moving Goods)
- **Safety Stock & Reorder Point (ROP)**:
  $$\sigma_{\text{eff}} = \max(\sigma_D,\ 0.25 \cdot \text{MA}_w)$$
  $$\text{Safety Stock} = \max\left(S_{\min},\ \lceil Z \cdot \sigma_{\text{eff}} \cdot \sqrt{L} \rceil\right)$$
  $$\text{ROP} = \max\left(2,\ \lceil (\text{MA}_w \cdot L) + \text{Safety Stock} \rceil\right)$$
  - Common $Z$ factors: `1.28` (90%), `1.65` (95%), `2.05` (98%).
- **Order-Up-To Target & Recommended Order Quantity**:
  $$\text{Target Stock} = \lceil \text{MA}_w \cdot (C + L) \cdot f_{\text{trend}} + \text{Safety Stock} \rceil$$
  $$\text{Order Qty} = \max(0,\ \text{Target Stock} - \text{Current Stock})$$

## 2. Mandatory Edge-Case Guardrails

- **Cold-Start SKUs (0 sales history):** Do not compute `ROP = 0`. Fall back to `min_fallback_stock` and prompt the user to record at least 7 days of sales.
- **Zero-Sale Days:** Include all calendar days in $[T-w+1, T]$ with `0` values before averaging.
- **Overstock Hold (Working Capital Protection):** If SKU is Class C and `days_of_supply > 25` while `current_stock > ROP`, set `recommended_qty = 0` and flag as `Overstock`.
- **Philippine Retail Demand Drivers:** Account for weekend rushes and bi-monthly paydays (15th & 30th/1st) when generating seeded validation datasets.

## 3. Backtesting & Accuracy Metrics

Run rolling one-step-ahead holdout tests (e.g., 60 days history / 30 days holdout):
- **MAE:** $\frac{1}{n}\sum |A_t - \hat{F}_t|$
- **WAPE:** $\frac{\sum |A_t - \hat{F}_t|}{\sum A_t} \times 100\%$ *(preferred over MAPE because retail SKUs have zero-sale days where MAPE divides by zero)*
- **Forecast Accuracy:** $\max(0,\ 100\% - \text{WAPE})$
- **ROP Lead-Time Coverage Rate:** Percentage of holdout days where computed $\text{ROP}_t \ge \sum_{k=0}^{L-1} A_{t+k}$ (measures real stockout prevention).
