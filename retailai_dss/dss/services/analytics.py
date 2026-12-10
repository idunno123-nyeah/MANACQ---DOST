import math
from datetime import timedelta
from decimal import Decimal
from django.db.models import Sum
from django.utils import timezone

from dss.models import (
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesTransaction,
    SpecialOccasion,
    StoreProfile,
)


def build_occasion_map(target_dates):
    """
    Maps each date in target_dates to its matching SpecialOccasion (exact date or recurring month/day).
    Exact-date store events take priority over recurring annual holidays if both fall on the same date.
    """
    occasions = list(SpecialOccasion.objects.all())
    exact_map = {}
    recurring_map = {}
    for occ in occasions:
        if occ.is_recurring:
            recurring_map[(occ.occasion_date.month, occ.occasion_date.day)] = occ
        else:
            exact_map[occ.occasion_date] = occ

    result = {}
    for d in target_dates:
        match = exact_map.get(d) or recurring_map.get((d.month, d.day))
        if match:
            result[d] = match
    return result


def get_calendar_dates(end_date, days=60):
    """Returns an ordered list of continuous calendar dates ending at end_date."""
    return [end_date - timedelta(days=i) for i in range(days - 1, -1, -1)]


def compute_moving_average_series(series, window):
    """Computes a causal moving average for each day in the series."""
    result = []
    for idx in range(len(series)):
        start = max(0, idx - window + 1)
        window_slice = series[start : idx + 1]
        result.append(round(sum(window_slice) / len(window_slice), 2))
    return result


def compute_weighted_ma(values):
    """Linearly weighted moving average giving slightly higher weight to recent days."""
    if not values:
        return 0.0
    n = len(values)
    weights = list(range(1, n + 1))
    return sum(v * w for v, w in zip(values, weights)) / sum(weights)


def compute_historical_estimates(full_series, window, chart_days, dow_multipliers=None, dates=None):
    """
    Computes strictly causal (out-of-sample) daily estimates for each displayed past day:
    each day's estimate uses ONLY strictly prior days (zero data leakage), so the owner
    can directly compare Actual Sold vs. Estimated Sold on the graph.
    """
    n = len(full_series)
    start_idx = max(0, n - chart_days)
    estimates = []
    for idx in range(start_idx, n):
        prior = full_series[max(0, idx - window) : idx]
        base = compute_weighted_ma(prior) if prior else float(full_series[idx])
        if dow_multipliers and dates:
            base = base * dow_multipliers[dates[idx].weekday()]
        estimates.append(round(max(0.0, base), 2))
    return estimates


def format_days_left_human(days_left):
    """Converts decimal days (like 0.7 days) into natural human speech."""
    if days_left >= 30.0:
        return "Over a month"
    if days_left < 0.4:
        return "A few hours"
    if days_left < 1.0:
        return "Less than 1 day"
    rounded = int(round(days_left))
    return "About 1 day" if rounded == 1 else f"About {rounded} days"


def _singularize_unit(unit):
    if unit == "pcs":
        return "pc"
    if unit.endswith(("xes", "ches", "shes")):
        return unit[:-2]
    if unit.endswith("s") and len(unit) > 3:
        return unit[:-1]
    return unit


def format_sales_pace_human(ma_daily, unit):
    """Converts decimal daily averages (like 8.4 or 0.4) into natural store wording."""
    singular = _singularize_unit(unit)
    if ma_daily >= 1.5:
        return f"around {int(round(ma_daily))} {unit} a day"
    if ma_daily >= 0.8:
        return f"about 1 {singular} a day"
    if ma_daily >= 0.4:
        return f"about 1 {singular} every 2 days"
    if ma_daily >= 0.15:
        return f"about 1 to 2 {unit} a week"
    return f"only a few {unit} a month"


def smooth_bulk_spikes(series):
    """
    Caps unusual one-time bulk/fiesta order spikes for demand forecasting only
    (does NOT alter real revenue, profit, or stock balances).
    Returns (smoothed_series, spikes_capped_count).
    """
    non_zero = sorted(v for v in series if v > 0)
    if len(non_zero) < 5:
        return list(series), 0
    median = non_zero[len(non_zero) // 2]
    if median < 2:
        return list(series), 0
    cap = max(int(round(median * 2.2)), median + 5)
    smoothed = []
    capped = 0
    for v in series:
        if v > cap:
            smoothed.append(cap)
            capped += 1
        else:
            smoothed.append(v)
    return smoothed, capped


def compute_store_analytics(
    store=None,
    window_override=None,
    horizon_days=60,
    chart_days=14,
    as_of_date=None,
):
   
    if store is None:
        store = StoreProfile.get_solo()

    if as_of_date is not None:
        end_date = as_of_date
    else:
        today_dt = timezone.localdate()
        has_today_sales = SalesTransaction.objects.filter(
            is_voided=False,
            sale_date=today_dt,
            product__is_active=True,
        ).exists()
        if has_today_sales:
            end_date = today_dt
        else:
            yesterday_dt = today_dt - timedelta(days=1)
            has_yesterday_sales = SalesTransaction.objects.filter(
                is_voided=False,
                sale_date=yesterday_dt,
                product__is_active=True,
            ).exists()
            # Exclude an unclosed today (₱0 so far) so morning/midnight views don't drag the forecast down
            end_date = yesterday_dt if has_yesterday_sales else today_dt
    horizon_days = max(60, int(horizon_days))
    chart_days = max(7, min(60, int(chart_days)))
    dates = get_calendar_dates(end_date, days=horizon_days)
    start_date = dates[0]
    recent_30_dates = set(dates[-30:])

    ma_window = int(window_override or store.ma_window_days or 7)
    service_z = float(store.service_level_z or Decimal("1.65"))
    coverage_days = int(store.coverage_days or 7)

    products = list(Product.objects.select_related("supplier").filter(is_active=True))

    from django.db.models import ExpressionWrapper, F, DecimalField, Min

    daily_rows = (
        SalesTransaction.objects.filter(
            is_voided=False,
            sale_date__gte=start_date,
            sale_date__lte=end_date,
            product__is_active=True,
        )
        .values("product_id", "sale_date")
        .annotate(
            qty=Sum("quantity_sold"),
            rev=Sum("total_amount"),
            cogs=Sum(
                ExpressionWrapper(
                    F("quantity_sold") * F("unit_cost"),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                )
            ),
        )
    )

    first_sale_rows = (
        SalesTransaction.objects.filter(is_voided=False, product__is_active=True)
        .values("product_id")
        .annotate(first_date=Min("sale_date"))
    )
    first_sale_map = {r["product_id"]: r["first_date"] for r in first_sale_rows}

    pending_po_rows = (
        PurchaseOrderItem.objects.filter(
            purchase_order__status=PurchaseOrder.STATUS_PENDING,
            product__is_active=True,
        )
        .values("product_id")
        .annotate(qty=Sum("quantity_ordered"))
    )
    pending_po_map = {r["product_id"]: int(r["qty"] or 0) for r in pending_po_rows}

    daily_qty_map = {p.id: {d: 0 for d in dates} for p in products}
    daily_rev_total = {d: 0.0 for d in dates}
    rev_30_by_prod = {p.id: 0.0 for p in products}
    units_30_by_prod = {p.id: 0 for p in products}
    profit_30_by_prod = {p.id: 0.0 for p in products}
    prod_cost_map = {p.id: float(p.unit_cost) for p in products}

    for row in daily_rows:
        pid = row["product_id"]
        dt = row["sale_date"]
        qty = int(row["qty"] or 0)
        rev = float(row["rev"] or 0.0)
        frozen_cogs = float(row["cogs"] or 0.0)
        if frozen_cogs <= 0.0 and qty > 0:
            frozen_cogs = qty * prod_cost_map[pid]
        if pid in daily_qty_map and dt in daily_qty_map[pid]:
            daily_qty_map[pid][dt] += qty
            daily_rev_total[dt] += rev
            if dt in recent_30_dates:
                rev_30_by_prod[pid] += rev
                units_30_by_prod[pid] += qty
                profit_30_by_prod[pid] += rev - frozen_cogs

    raw_total_revenue = sum(rev_30_by_prod.values())
    total_revenue_denom = raw_total_revenue or 1.0
    total_profit_30 = sum(profit_30_by_prod.values())
    overall_margin_pct = round((total_profit_30 / total_revenue_denom) * 100.0, 1) if raw_total_revenue > 0 else 0.0

    # Day-of-Week Purchasing Pattern (Mon=0 .. Sun=6) over 60 days
    dow_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    dow_full_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow_sums = [0.0] * 7
    dow_counts = [0] * 7
    payday_vals = []
    regular_vals = []

    for d in dates:
        day_rev = daily_rev_total[d]
        dow_sums[d.weekday()] += day_rev
        dow_counts[d.weekday()] += 1
        if d.day in (15, 16, 30, 31, 1):
            payday_vals.append(day_rev)
        else:
            regular_vals.append(day_rev)

    dow_avgs = [round(dow_sums[i] / max(1, dow_counts[i]), 2) for i in range(7)]
    busiest_idx = max(range(7), key=lambda i: dow_avgs[i])
    busiest_day_name = dow_full_names[busiest_idx]
    weekday_avg = sum(dow_avgs[:5]) / 5.0
    weekend_avg = sum(dow_avgs[5:]) / 2.0
    weekend_lift_pct = round(((weekend_avg - weekday_avg) / max(1.0, weekday_avg)) * 100.0, 1) if weekday_avg > 0 else 0.0

    payday_avg = sum(payday_vals) / max(1, len(payday_vals))
    regular_avg = sum(regular_vals) / max(1, len(regular_vals))
    payday_lift_pct = round(((payday_avg - regular_avg) / max(1.0, regular_avg)) * 100.0, 1) if regular_avg > 0 else 0.0

    # Dynamic ABC / Pareto Ranking by descending 30-day revenue
    sorted_by_rev = sorted(products, key=lambda p: rev_30_by_prod[p.id], reverse=True)
    cumulative_pct = 0.0
    abc_map = {}
    for p in sorted_by_rev:
        rev = rev_30_by_prod[p.id]
        share = (rev / total_revenue_denom) * 100.0
        if cumulative_pct < 70.0:
            tier = "A"
            movement = "Best-Seller"
        elif cumulative_pct < 90.0:
            tier = "B"
            movement = "Steady"
        else:
            tier = "C"
            movement = "Slow-Moving"
        cumulative_pct += share
        abc_map[p.id] = {
            "tier": tier,
            "movement": movement,
            "share": round(share, 2),
            "revenue": round(rev, 2),
            "profit": round(profit_30_by_prod[p.id], 2),
        }

    # Pre-build Special Occasion map covering chart history + upcoming coverage horizon
    hist_dates = dates[-chart_days:]
    future_dates = [end_date + timedelta(days=i) for i in range(1, 8)]
    coverage_horizon_dates = [end_date + timedelta(days=i) for i in range(1, max(7, coverage_days) + 1)]
    occasion_map = build_occasion_map(hist_dates + coverage_horizon_dates)

    enriched = []
    for p in products:
        full_series = [daily_qty_map[p.id][d] for d in dates]
        first_dt = first_sale_map.get(p.id)
        history_days = ((end_date - first_dt).days + 1) if first_dt else 0

        if history_days >= 30:
            confidence_level = "High"
            confidence_label = f"High ({history_days}d data)"
        elif history_days >= 7:
            confidence_level = "Medium"
            confidence_label = f"Learning ({history_days}d data)"
        else:
            confidence_level = "Low"
            confidence_label = f"New Item ({history_days}d data)"

        # Smooth unusual bulk/fiesta spikes for demand estimation only
        smoothed_series, spikes_smoothed = smooth_bulk_spikes(full_series)
        win = min(ma_window, len(smoothed_series) // 2)
        recent_slice = smoothed_series[-win:]
        prior_slice = smoothed_series[-(2 * win) : -win]

        # For newly added items (< ma_window days of history), average only over active history days
        if 0 < history_days < win:
            active_recent = smoothed_series[-history_days:]
            ma_daily = sum(active_recent) / len(active_recent)
            wma_daily = compute_weighted_ma(active_recent)
            prior_ma = ma_daily
        else:
            ma_daily = sum(recent_slice) / len(recent_slice)
            wma_daily = compute_weighted_ma(recent_slice)
            prior_ma = sum(prior_slice) / max(1, len(prior_slice))

        if prior_ma > 0.05:
            trend_pct = ((ma_daily - prior_ma) / prior_ma) * 100.0
        else:
            trend_pct = 15.0 if ma_daily > 0.2 else 0.0

        if trend_pct >= 5.0:
            trend_label = "Rising"
            trend_factor = round(1.0 + min(0.25, (trend_pct / 100.0) * 0.75), 3)
        elif trend_pct <= -5.0:
            trend_label = "Declining"
            trend_factor = round(1.0 + max(-0.20, (trend_pct / 100.0) * 0.75), 3)
        else:
            trend_label = "Stable"
            trend_factor = 1.00

        variance = sum((v - ma_daily) ** 2 for v in recent_slice) / len(recent_slice)
        std_dev = math.sqrt(variance)

        abc_info = abc_map[p.id]
        tier = abc_info["tier"]
        unit = p.unit_label or "pcs"
        singular = _singularize_unit(unit)
        cold_start = units_30_by_prod[p.id] == 0
        pending_po_qty = pending_po_map.get(p.id, 0)

        # Differentiated service-level Z by ABC class (protects best-sellers, saves cash on slow items)
        if tier == "A":
            effective_z = service_z
            service_target_pct = 95 if service_z >= 1.65 else (98 if service_z >= 2.0 else 90)
        elif tier == "B":
            effective_z = min(service_z, 1.28)
            service_target_pct = 90
        else:
            effective_z = min(service_z, 0.84)
            service_target_pct = 80

        # Calculate extra demand from tracked Special Occasions within the upcoming coverage window (Group A & B)
        occasion_extra_qty = 0
        upcoming_occ_names = []
        if not cold_start and tier in ("A", "B"):
            extra_float = 0.0
            for cov_d in coverage_horizon_dates[:coverage_days]:
                occ = occasion_map.get(cov_d)
                if occ and occ.multiplier > 1.0:
                    extra_float += (occ.multiplier - 1.0) * ma_daily * trend_factor
                    if occ.name not in upcoming_occ_names:
                        upcoming_occ_names.append(occ.name)
            occasion_extra_qty = int(math.ceil(extra_float)) if extra_float >= 0.4 else 0

        if cold_start:
            safety_stock = max(2, round(p.min_fallback_stock * 0.3))
            demand_during_lead = 0.0
            rop = p.min_fallback_stock
            days_left = 99.0
            expected_stock_on_arrival = p.current_stock
            coverage_need = p.min_fallback_stock * 2
            target_stock = coverage_need
        else:
            effective_sigma = max(std_dev, ma_daily * 0.25)
            safety_stock = max(
                3 if tier == "A" else 1,
                math.ceil(effective_z * effective_sigma * math.sqrt(p.lead_time_days)),
            )
            demand_during_lead = ma_daily * p.lead_time_days
            rop = max(2, math.ceil(demand_during_lead + safety_stock))
            days_left = (p.current_stock / ma_daily) if ma_daily > 0.05 else 99.0
            # Lost-sales retail math: shelf floors at 0 while waiting for delivery (no backorders)
            expected_stock_on_arrival = max(
                0, int(round(p.current_stock - ma_daily * trend_factor * p.lead_time_days))
            )
            coverage_need = math.ceil(ma_daily * coverage_days * trend_factor)
            target_stock = coverage_need + occasion_extra_qty + safety_stock

        full_suggested_qty = max(0, target_stock - expected_stock_on_arrival)
        raw_recommended = max(0, full_suggested_qty - pending_po_qty)

        days_left_text = format_days_left_human(days_left)
        pace_text = format_sales_pace_human(ma_daily, unit)
        delivery_duration = "1 day" if p.lead_time_days == 1 else f"{p.lead_time_days} days"
        stock_val_num = round(p.current_stock * float(p.unit_cost), 2)
        cushion_label = f"{safety_stock}-{singular} safety cushion"
        occ_clause = (
            f" + {occasion_extra_qty} extra for {upcoming_occ_names[0]}"
            if occasion_extra_qty > 0 and upcoming_occ_names
            else ""
        )

        abs_trend = abs(int(round(trend_pct)))
        if trend_label == "Rising" and abs_trend >= 5:
            trend_bit = f" and demand is up +{abs_trend}% recently"
            trend_low_note = f" Sales picked up +{abs_trend}% recently."
        elif trend_label == "Declining" and abs_trend >= 5:
            trend_bit = f" — sales slowed {abs_trend}% lately"
            trend_low_note = f" Sales slowed {abs_trend}% lately, so we trimmed the order."
        else:
            trend_bit = ""
            trend_low_note = ""

        lead_time_shortfall = max(0.0, p.lead_time_days - days_left) if not cold_start else 0.0
        lead_time_risk = round(lead_time_shortfall * ma_daily * float(p.selling_price), 2)

        if cold_start and p.current_stock <= rop:
            if pending_po_qty > 0:
                status = "On Order"
                recommended_qty = 0
                explanation = (
                    f"New item with {p.current_stock} {unit} left, and {pending_po_qty} {unit} "
                    f"are already on a pending supplier order — wait for delivery."
                )
            else:
                status = "Low"
                recommended_qty = full_suggested_qty
                explanation = (
                    f"New item with only {p.current_stock} {unit} left. "
                    f"Record sales for a few more days so we can learn how fast your customers buy it."
                )
        elif tier == "C" and not cold_start and days_left > 25.0 and p.current_stock > rop:
            status = "Overstock"
            recommended_qty = 0
            explanation = (
                f"Sells slowly ({pace_text}), and you still have {p.current_stock} {unit} left — enough for {days_left_text.lower()}. "
                f"About ₱{int(round(stock_val_num)):,} of your cash is sitting on the shelf, so hold off on buying more."
            )
        elif p.current_stock <= math.ceil(rop * 0.65):
            if pending_po_qty > 0:
                status = "On Order"
                recommended_qty = 0
                if pending_po_qty < full_suggested_qty:
                    explanation = (
                        f"Only {p.current_stock} {unit} left — you have {pending_po_qty} {unit} on a pending supplier order "
                        f"(AI suggested {full_suggested_qty}). Wait for delivery before ordering again."
                    )
                else:
                    explanation = (
                        f"Only {p.current_stock} {unit} left, and you already have {pending_po_qty} {unit} "
                        f"on a pending supplier order — just wait for delivery."
                    )
            else:
                status = "Critical"
                recommended_qty = full_suggested_qty
                if p.current_stock == 0:
                    lead_in = f"Out of stock right now (sells {pace_text}{trend_bit})"
                elif days_left < 1.0:
                    lead_in = f"Only {p.current_stock} {unit} left (sells {pace_text}{trend_bit}) — this could sell out today"
                else:
                    lead_in = f"Only {p.current_stock} {unit} left (sells {pace_text}{trend_bit}) — enough for {days_left_text.lower()}"

                if lead_time_risk >= 100:
                    risk_clause = f", risking about ₱{int(round(lead_time_risk)):,} in missed sales while waiting {delivery_duration} for delivery."
                else:
                    risk_clause = f", and delivery takes {delivery_duration}."

                action_clause = (
                    f" Order +{recommended_qty} {unit} today to cover {coverage_days} days{occ_clause} "
                    f"plus a {cushion_label}."
                )
                explanation = lead_in + risk_clause + action_clause
        elif p.current_stock <= rop:
            if pending_po_qty > 0:
                status = "On Order"
                recommended_qty = 0
                if pending_po_qty < full_suggested_qty:
                    explanation = (
                        f"You have {p.current_stock} {unit} left — {pending_po_qty} {unit} are on a pending supplier order "
                        f"(AI suggested {full_suggested_qty}). Wait for delivery."
                    )
                else:
                    explanation = (
                        f"You have {p.current_stock} {unit} left ({days_left_text.lower()}), and {pending_po_qty} {unit} "
                        f"are already on a pending supplier order — wait for delivery."
                    )
            else:
                status = "Low"
                recommended_qty = full_suggested_qty
                explanation = (
                    f"You have {p.current_stock} {unit} left ({days_left_text.lower()} at {pace_text}).{trend_low_note} "
                    f"Order +{recommended_qty} {unit} soon to cover {coverage_days} days{occ_clause} plus a {cushion_label}."
                )
        else:
            status = "Healthy"
            recommended_qty = 0
            explanation = (
                f"Good stock: {p.current_stock} {unit} on hand — enough for {days_left_text.lower()} at {pace_text}. "
                f"No need to restock yet."
            )

        est_order_cost = round(recommended_qty * float(p.unit_cost), 2)
        est_order_revenue = round(recommended_qty * float(p.selling_price), 2)
        est_order_profit = round(recommended_qty * (float(p.selling_price) - float(p.unit_cost)), 2)
        stock_pct = min(100, int(round((p.current_stock / max(1, rop * 1.8)) * 100)))
        margin_pct = (
            round(((float(p.selling_price) - float(p.unit_cost)) / float(p.selling_price)) * 100.0, 1)
            if float(p.selling_price) > 0
            else 0.0
        )

        # Potential sales lost if a Critical/Low item is not restocked in time
        shortfall_days = max(0.0, (p.lead_time_days + 2) - days_left) if status in ("Critical", "Low") else 0.0
        revenue_at_risk = round(shortfall_days * ma_daily * float(p.selling_price), 2)

        # Monthly stock turnover (units sold in 30d / current stock)
        turnover_30d = round(units_30_by_prod[p.id] / max(1, p.current_stock), 1)

        # Build chart window + strictly causal past estimates + 7-day future forecast for this single product
        hist_slice = full_series[-chart_days:]
        ma_slice = compute_moving_average_series(smoothed_series[-chart_days:], min(ma_window, chart_days))
        est_past_slice = compute_historical_estimates(smoothed_series, ma_window, chart_days)
        forecast_daily_val = round(max(0.0, wma_daily * trend_factor), 1)

        if spikes_smoothed == 1:
            explanation += " (Note: 1 unusual bulk-order spike was smoothed so you don't overbuy.)"
        elif spikes_smoothed > 1:
            explanation += f" (Note: {spikes_smoothed} unusual bulk-order spikes were smoothed so you don't overbuy.)"

        enriched.append(
            {
                "product": p,
                "id": p.id,
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "unit_label": unit,
                "supplier": p.supplier.name if p.supplier else p.supplier_name,
                "supplier_id": p.supplier_id,
                "supplier_contact": p.supplier.contact_number if p.supplier else "",
                "supplier_contact_person": p.supplier.contact_person if p.supplier else "",
                "supplier_notes": p.supplier.notes if p.supplier else "",
                "history_days": history_days,
                "confidence_level": confidence_level,
                "confidence_label": confidence_label,
                "spikes_smoothed": spikes_smoothed,
                "unit_cost": float(p.unit_cost),
                "selling_price": float(p.selling_price),
                "margin_pct": margin_pct,
                "stock": p.current_stock,
                "stock_value": round(p.current_stock * float(p.unit_cost), 2),
                "lead_time": p.lead_time_days,
                "units_sold": units_30_by_prod[p.id],
                "revenue": abc_info["revenue"],
                "profit": abc_info["profit"],
                "revenue_share": abc_info["share"],
                "abc_tier": tier,
                "movement": abc_info["movement"],
                "ma_daily": round(ma_daily, 2),
                "wma_daily": round(wma_daily, 2),
                "prior_ma": round(prior_ma, 2),
                "trend_pct": round(trend_pct, 1),
                "trend_label": trend_label,
                "std_dev": round(std_dev, 2),
                "demand_during_lead": round(demand_during_lead, 1),
                "safety_stock": safety_stock,
                "service_target_pct": service_target_pct,
                "rop": rop,
                "coverage_need": coverage_need,
                "occasion_extra_qty": occasion_extra_qty,
                "occasion_names": upcoming_occ_names,
                "expected_stock_on_arrival": expected_stock_on_arrival,
                "pending_po_qty": pending_po_qty,
                "target_stock": target_stock,
                "days_left": round(min(99.0, days_left), 1),
                "days_left_text": days_left_text,
                "pace_text": pace_text,
                "turnover_30d": turnover_30d,
                "revenue_at_risk": revenue_at_risk,
                "lead_time_risk": lead_time_risk,
                "status": status,
                "recommended_qty": recommended_qty,
                "est_order_cost": est_order_cost,
                "est_order_revenue": est_order_revenue,
                "est_order_profit": est_order_profit,
                "explanation": explanation,
                "stock_pct": stock_pct,
                "series": hist_slice,
                "ma_series": ma_slice,
                "est_series": est_past_slice,
                "forecast_7d_val": forecast_daily_val,
                "full_series": full_series,
            }
        )

    urgency_rank = {"Critical": 0, "Low": 1, "On Order": 2, "Healthy": 3, "Overstock": 4}
    enriched.sort(key=lambda r: (urgency_rank[r["status"]], -r["revenue"]))

    # Group items that need buying by Supplier (ready for separate Messenger/SMS orders & POs)
    supplier_groups_map = {}
    for r in enriched:
        if r["recommended_qty"] <= 0:
            continue
        s_name = r["supplier"] or "General Supplier"
        if s_name not in supplier_groups_map:
            supplier_groups_map[s_name] = {
                "supplier_name": s_name,
                "supplier_id": r["supplier_id"],
                "contact_person": r["supplier_contact_person"],
                "contact_number": r["supplier_contact"],
                "notes": r["supplier_notes"],
                "items": [],
                "product_ids": [],
                "est_cost": 0.0,
            }
        grp = supplier_groups_map[s_name]
        grp["items"].append(r)
        grp["product_ids"].append(r["id"])
        grp["est_cost"] = round(grp["est_cost"] + r["est_order_cost"], 2)

    supplier_order_groups = sorted(
        supplier_groups_map.values(),
        key=lambda g: g["est_cost"],
        reverse=True,
    )

    # Category revenue & profit breakdown
    cat_rev = {}
    cat_profit = {}
    for r in enriched:
        cat_rev[r["category"]] = cat_rev.get(r["category"], 0.0) + r["revenue"]
        cat_profit[r["category"]] = cat_profit.get(r["category"], 0.0) + r["profit"]
    max_cat = max(cat_rev.values(), default=1.0) or 1.0
    categories_summary = [
        {
            "category": cat,
            "revenue": round(val, 2),
            "profit": round(cat_profit[cat], 2),
            "share": round((val / total_revenue_denom) * 100.0, 1),
            "bar_pct": int(round((val / max_cat) * 100)),
        }
        for cat, val in sorted(cat_rev.items(), key=lambda x: x[1], reverse=True)
    ]

    # ABC tier summary
    abc_summary = []
    for tier_code, label, desc in [
        ("A", "Best-Sellers (Group A)", "Your top-earning items (~70% of sales). Never let these run out."),
        ("B", "Steady Items (Group B)", "Regular everyday items (~20% of sales). Restock normally."),
        ("C", "Slow-Moving Items (Group C)", "Sells slowly (~10% of sales). Buy small amounts so cash isn't stuck."),
    ]:
        items = [r for r in enriched if r["abc_tier"] == tier_code]
        tier_rev = sum(r["revenue"] for r in items)
        tier_profit = sum(r["profit"] for r in items)
        abc_summary.append(
            {
                "tier": tier_code,
                "label": label,
                "desc": desc,
                "count": len(items),
                "revenue": round(tier_rev, 2),
                "profit": round(tier_profit, 2),
                "share": round((tier_rev / total_revenue_denom) * 100.0, 1),
                "inventory_value": round(sum(r["stock_value"] for r in items), 2),
            }
        )

    # Whole-Store Daily Revenue Chart (in Pesos!) + Next-7-Day Forecast
    today_real = timezone.localdate()
    hist_labels = [d.strftime("%a, %b %d") for d in hist_dates]
    future_labels = [d.strftime("%a, %b %d") + " (Est)" for d in future_dates]
    hist_full_dates = [d.strftime("%A, %b %d, %Y") for d in hist_dates]
    future_full_dates = [
        d.strftime("%A, %b %d, %Y (Today's Forecast)") if d == today_real else d.strftime("%A, %b %d, %Y (Forecast)")
        for d in future_dates
    ]

    chart_occasions = [
        {
            "name": occasion_map[d].name,
            "impact_label": occasion_map[d].impact_pct_label,
            "multiplier": occasion_map[d].multiplier,
            "notes": occasion_map[d].notes,
        }
        if d in occasion_map
        else None
        for d in (hist_dates + future_dates)
    ]

    upcoming_occasions = []
    for offset in range(0, 8):
        check_d = end_date + timedelta(days=offset)
        occ = occasion_map.get(check_d)
        if occ:
            when_txt = "Today" if offset == 0 else ("Tomorrow" if offset == 1 else f"In {offset} days")
            upcoming_occasions.append(
                {
                    "name": occ.name,
                    "date": check_d,
                    "date_label": check_d.strftime("%a, %b %d"),
                    "when_text": when_txt,
                    "impact_label": occ.impact_pct_label,
                    "impact_level": occ.impact_level,
                    "notes": occ.notes,
                }
            )

    full_store_rev = [round(daily_rev_total[d], 2) for d in dates]
    store_rev_series = full_store_rev[-chart_days:]
    store_ma_series = compute_moving_average_series(store_rev_series, min(ma_window, chart_days))
    recent_rev_wma = compute_weighted_ma(store_rev_series[-min(ma_window, len(store_rev_series)) :])

    # Apply realistic day-of-week shape + tracked Special Occasion multipliers to the 7-day forecast
    overall_daily_avg = sum(dow_avgs) / 7.0 or 1.0
    dow_multipliers = [dow_avgs[i] / overall_daily_avg for i in range(7)]
    store_est_past = compute_historical_estimates(
        full_store_rev, ma_window, chart_days, dow_multipliers=dow_multipliers, dates=dates
    )
    store_forecast_7d = []
    store_forecast_reasons = []
    for fd in future_dates:
        ratio = dow_multipliers[fd.weekday()]
        occ = occasion_map.get(fd)
        occ_mult = occ.multiplier if occ else 1.0
        est_val = round(recent_rev_wma * ratio * occ_mult, 2)
        store_forecast_7d.append(est_val)

        day_name = dow_full_names[fd.weekday()]
        diff_pct = int(round((ratio - 1.0) * 100.0))
        if diff_pct >= 6:
            reason = f"{day_name}s are usually +{diff_pct}% busier at your store"
        elif diff_pct <= -6:
            reason = f"{day_name}s are usually {abs(diff_pct)}% quieter than average"
        else:
            reason = f"Typical {day_name} pace based on your last {ma_window} days"
        if occ:
            if occ.multiplier != 1.0:
                reason += f" • 🎉 Special occasion: {occ.name} ({occ.impact_pct_label})"
            else:
                reason += f" • 🎉 Special occasion: {occ.name}"
        if fd.day in (15, 16, 30, 31, 1):
            reason += " • Near payday (real sales may run even higher)"
        store_forecast_reasons.append(reason)

    est_7d_total = int(round(sum(store_forecast_7d)))
    occ_summary_note = ""
    if upcoming_occasions:
        occ_names = ", ".join(o["name"] for o in upcoming_occasions[:2])
        occ_summary_note = f" (includes upcoming occasion: {occ_names})"
    store_forecast_summary = (
        f"Estimated total: about ₱{est_7d_total:,} over the next 7 days{occ_summary_note} — "
        f"based on your recent {ma_window}-day pace adjusted for busier weekends and quieter weekdays. "
        f"Hover any purple dot to see why."
    )

    cash_in_slow_stock = round(
        sum(r["stock_value"] for r in enriched if r["status"] == "Overstock" or r["abc_tier"] == "C"),
        2,
    )
    total_revenue_at_risk = round(sum(r["revenue_at_risk"] for r in enriched), 2)

    return {
        "store": store,
        "ma_window": ma_window,
        "service_z": service_z,
        "coverage_days": coverage_days,
        "chart_days": chart_days,
        "dates_14": hist_labels,
        "future_labels": future_labels,
        "full_date_labels": hist_full_dates + future_full_dates,
        "future_dates": future_dates,
        "occasion_map": occasion_map,
        "chart_occasions": chart_occasions,
        "upcoming_occasions": upcoming_occasions,
        "total_revenue": round(raw_total_revenue, 2),
        "total_profit": round(total_profit_30, 2),
        "overall_margin_pct": overall_margin_pct,
        "cash_in_slow_stock": cash_in_slow_stock,
        "total_revenue_at_risk": total_revenue_at_risk,
        "busiest_day_name": busiest_day_name,
        "weekend_lift_pct": weekend_lift_pct,
        "payday_lift_pct": payday_lift_pct,
        "dow_chart": {
            "labels": dow_names,
            "values": dow_avgs,
            "busiest_idx": busiest_idx,
        },
        "products": enriched,
        "supplier_order_groups": supplier_order_groups,
        "frequent_products": sorted(enriched, key=lambda r: r["units_sold"], reverse=True)[:6],
        "top_profit_products": sorted(enriched, key=lambda r: r["profit"], reverse=True)[:6],
        "categories_summary": categories_summary,
        "abc_summary": abc_summary,
        "critical_count": sum(1 for r in enriched if r["status"] == "Critical"),
        "low_count": sum(1 for r in enriched if r["status"] in ("Critical", "Low")),
        "on_order_count": sum(1 for r in enriched if r["status"] == "On Order"),
        "overstock_count": sum(1 for r in enriched if r["status"] == "Overstock"),
        "healthy_count": sum(1 for r in enriched if r["status"] == "Healthy"),
        "inventory_value": round(sum(r["stock_value"] for r in enriched), 2),
        "pending_restock_cost": round(sum(r["est_order_cost"] for r in enriched), 2),
        "pending_restock_revenue": round(sum(r["est_order_revenue"] for r in enriched), 2),
        "pending_restock_profit": round(sum(r["est_order_profit"] for r in enriched), 2),
        "agg_chart": {
            "mode": "revenue",
            "unit": "₱",
            "labels": hist_labels + future_labels,
            "full_labels": hist_full_dates + future_full_dates,
            "actual": store_rev_series + [None] * 7,
            "ma": store_ma_series + [None] * 7,
            "estimated_past": store_est_past + [None] * 7,
            "forecast": [None] * (len(hist_labels) - 1) + [store_est_past[-1]] + store_forecast_7d,
            "forecast_reasons": [None] * len(hist_labels) + store_forecast_reasons,
            "occasions": chart_occasions,
            "forecast_summary": store_forecast_summary,
        },
    }
