import math
from datetime import timedelta
from django.db.models import Sum
from django.utils import timezone

from dss.models import Product, SalesTransaction, StoreProfile
from dss.services.analytics import smooth_bulk_spikes


def run_accuracy_backtest(store=None, holdout_days=30):
    """
    Phase 3 Functional & Recommendation Accuracy Validation (DOST Specific Objective 3):
    Evaluates:
      1. Weekly (7-Day) Rolling Demand Accuracy (1 - WAPE_weekly) — matches real weekly
         store restocking and avoids unfair 0-vs-0.3 daily penalties on slow-moving items.
      2. Daily Mean Absolute Error (MAE).
      3. ROP Lead-Time Coverage Rate (how often computed ROP prevents stockouts during delivery wait).
    """
    if store is None:
        store = StoreProfile.get_solo()

    today_dt = timezone.localdate()
    has_today = SalesTransaction.objects.filter(is_voided=False, sale_date=today_dt, product__is_active=True).exists()
    if has_today:
        end_date = today_dt
    else:
        yesterday_dt = today_dt - timedelta(days=1)
        has_yest = SalesTransaction.objects.filter(is_voided=False, sale_date=yesterday_dt, product__is_active=True).exists()
        end_date = yesterday_dt if has_yest else today_dt
    total_days = holdout_days + 30
    dates = [end_date - timedelta(days=i) for i in range(total_days - 1, -1, -1)]
    ma_window = store.ma_window_days or 7
    service_z = float(store.service_level_z)

    products = list(Product.objects.filter(is_active=True))
    daily_rows = (
        SalesTransaction.objects.filter(
            is_voided=False,
            sale_date__gte=dates[0],
            sale_date__lte=end_date,
        )
        .values("product_id", "sale_date")
        .annotate(qty=Sum("quantity_sold"))
    )

    grid = {p.id: {d: 0 for d in dates} for p in products}
    for row in daily_rows:
        if row["product_id"] in grid and row["sale_date"] in grid[row["product_id"]]:
            grid[row["product_id"]][row["sale_date"]] += int(row["qty"] or 0)

    total_daily_abs_err = 0.0
    total_daily_pts = 0
    total_weekly_abs_err = 0.0
    total_weekly_actual = 0.0
    rop_lead_covered = 0
    rop_lead_checks = 0
    sku_results = []

    for p in products:
        raw_series = [grid[p.id][d] for d in dates]
        if sum(raw_series) == 0:
            continue

        # Skip brand-new SKUs with < 14 days of active span in holdout backtesting
        first_nonzero = next((idx for idx, v in enumerate(raw_series) if v > 0), len(raw_series))
        if len(raw_series) - first_nonzero < 14:
            continue

        smoothed, _ = smooth_bulk_spikes(raw_series)

        sku_daily_err = 0.0
        sku_daily_pts = 0
        sku_weekly_err = 0.0
        sku_weekly_actual = 0.0
        sku_covered = 0
        sku_checks = 0

        start_idx = max(ma_window, len(raw_series) - holdout_days)
        for i in range(start_idx, len(raw_series)):
            window_vals = smoothed[i - ma_window : i]
            pred_daily = sum(window_vals) / len(window_vals)
            actual_daily = raw_series[i]

            sku_daily_err += abs(actual_daily - pred_daily)
            sku_daily_pts += 1

            # Weekly (7-day) demand forecast vs actual 7-day demand (matches weekly restocking)
            if i + 7 <= len(raw_series):
                pred_7d = pred_daily * 7.0
                actual_7d = sum(raw_series[i : i + 7])
                sku_weekly_err += abs(actual_7d - pred_7d)
                sku_weekly_actual += actual_7d

            # Check whether computed ROP covers actual lead-time demand
            if i + p.lead_time_days <= len(raw_series):
                variance = sum((v - pred_daily) ** 2 for v in window_vals) / len(window_vals)
                sigma = max(math.sqrt(variance), pred_daily * 0.25)
                safety = max(1, math.ceil(service_z * sigma * math.sqrt(p.lead_time_days)))
                rop = max(2, math.ceil(pred_daily * p.lead_time_days + safety))
                actual_lead_demand = sum(raw_series[i : i + p.lead_time_days])
                sku_checks += 1
                if rop >= actual_lead_demand:
                    sku_covered += 1

        total_daily_abs_err += sku_daily_err
        total_daily_pts += sku_daily_pts
        total_weekly_abs_err += sku_weekly_err
        total_weekly_actual += sku_weekly_actual
        rop_lead_covered += sku_covered
        rop_lead_checks += sku_checks

        mae = sku_daily_err / max(1, sku_daily_pts)
        wape_weekly = (sku_weekly_err / max(1.0, sku_weekly_actual)) * 100.0
        service_rate = (sku_covered / max(1, sku_checks)) * 100.0

        sku_results.append(
            {
                "sku": p.sku,
                "name": p.name,
                "mae": round(mae, 2),
                "wape": round(wape_weekly, 1),
                "forecast_accuracy": round(max(0.0, 100.0 - wape_weekly), 1),
                "rop_coverage_rate": round(service_rate, 1),
            }
        )

    overall_mae = round(total_daily_abs_err / max(1, total_daily_pts), 2)
    overall_wape = round((total_weekly_abs_err / max(1.0, total_weekly_actual)) * 100.0, 1)
    overall_accuracy = round(max(0.0, 100.0 - overall_wape), 1)
    overall_rop_coverage = round((rop_lead_covered / max(1, rop_lead_checks)) * 100.0, 1)

    return {
        "holdout_days": holdout_days,
        "ma_window": ma_window,
        "overall_mae": overall_mae,
        "overall_wape": overall_wape,
        "overall_accuracy": overall_accuracy,
        "overall_rop_coverage": overall_rop_coverage,
        "evaluated_skus": len(sku_results),
        "sku_results": sku_results,
    }
