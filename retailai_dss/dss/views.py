import csv
import json
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    IsoEvaluationForm,
    ManualSaleForm,
    ProductForm,
    SpecialOccasionForm,
    StoreProfileForm,
    SupplierForm,
)
from .models import (
    CsvImportBatch,
    DeliveryDiscrepancyReport,
    IsoEvaluation,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesTransaction,
    SpecialOccasion,
    StockMovement,
    StoreProfile,
    Supplier,
)
from .services.analytics import compute_store_analytics
from .services.backtest import run_accuracy_backtest
from .services.csv_importer import import_sales_csv_file


def user_is_owner(user):
    if not user.is_authenticated:
        return False
    profile = getattr(user, "staff_profile", None)
    return user.is_superuser or (profile.is_owner if profile else False)


def owner_required(view_func):
    """RBAC decorator restricting owner-only actions from Authorized Store Staff."""

    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not user_is_owner(request.user):
            messages.error(request, "Permission denied: This action is restricted to the Business Owner.")
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)

    return _wrapped


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            return redirect("dashboard")
        messages.error(request, "Invalid username or password. Try 'owner' / 'owner1234' or 'staff' / 'staff1234'.")

    return render(request, "dss/login.html", {"store": StoreProfile.get_solo()})


@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "Signed out of your store.")
    return redirect("login")


def set_language_view(request):
    """Switches UI language between English (en), Tagalog (tl), and Hiligaynon (hil)."""
    if request.method == "POST":
        lang = request.POST.get("lang", "en")
        if lang in ("en", "tl", "hil"):
            request.session["ui_lang"] = lang
    return redirect(request.META.get("HTTP_REFERER") or "dashboard")


@login_required
def dashboard_view(request):
    store = StoreProfile.get_solo()
    selected_sku = request.GET.get("sku", "ALL")
    selected_window = int(request.GET.get("window", store.ma_window_days))
    analytics = compute_store_analytics(store, window_override=selected_window)

    today = timezone.localdate()
    today_sales_qs = SalesTransaction.objects.filter(is_voided=False, sale_date=today)
    today_revenue = today_sales_qs.aggregate(total=Sum("total_amount"))["total"] or Decimal("0.00")
    recorded_today = today_sales_qs.exclude(source=SalesTransaction.SOURCE_SEEDED).exists()
    pending_po_count = PurchaseOrder.objects.filter(status=PurchaseOrder.STATUS_PENDING).count()

    chart_payload = analytics["agg_chart"]
    chart_title = "All Best-Sellers Combined"
    if selected_sku != "ALL":
        match = next((r for r in analytics["products"] if r["sku"] == selected_sku), None)
        if match:
            chart_title = match["name"]
            chart_payload = {
                "labels": analytics["dates_14"],
                "actual": match["series"],
                "ma": match["ma_series"],
                "rop": match["rop"],
            }

    urgent_items = [r for r in analytics["products"] if r["status"] in ("Critical", "Low")][:6]
    recent_movements = StockMovement.objects.select_related("product")[:6]

    return render(
        request,
        "dss/dashboard.html",
        {
            "active_nav": "dashboard",
            "page_title": "Home Overview",
            "page_subtitle": "Quick look at today's tasks, low-stock items, and sales",
            "analytics": analytics,
            "today_revenue": today_revenue,
            "recorded_today": recorded_today,
            "pending_po_count": pending_po_count,
            "urgent_items": urgent_items,
            "recent_movements": recent_movements,
            "selected_sku": selected_sku,
            "selected_window": selected_window,
            "chart_title": chart_title,
            "chart_json": json.dumps(chart_payload),
        },
    )


@login_required
def sales_view(request):
    products = Product.objects.filter(is_active=True)
    today = timezone.localdate()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "manual_sale":
            form = ManualSaleForm(request.POST)
            if form.is_valid():
                with transaction.atomic():
                    tx = form.save(commit=False)
                    tx.unit_price = tx.product.selling_price
                    tx.source = SalesTransaction.SOURCE_MANUAL
                    tx.recorded_by = request.user
                    tx.save()

                    prod = tx.product
                    prod.current_stock = max(0, prod.current_stock - tx.quantity_sold)
                    prod.save(update_fields=["current_stock", "updated_at"])

                    StockMovement.objects.create(
                        product=prod,
                        movement_type=StockMovement.TYPE_SALE,
                        quantity_delta=-tx.quantity_sold,
                        balance_after=prod.current_stock,
                        reference_note=f"Manual Sale ({tx.sale_date})",
                        created_by=request.user,
                    )
                messages.success(
                    request,
                    f"Recorded {tx.quantity_sold} units of {tx.product.name}. Stock & AI averages updated.",
                )
            else:
                first_err = next(iter(form.errors.values()))[0] if form.errors else "Invalid entry."
                messages.error(request, f"Could not record sale: {first_err}")
            return redirect("sales")

        if action == "daily_tally":
            tally_date_str = request.POST.get("tally_date") or str(today)
            try:
                parsed_tally_dt = datetime.strptime(tally_date_str, "%Y-%m-%d").date()
                if parsed_tally_dt > today or parsed_tally_dt < today - timedelta(days=1095):
                    messages.error(request, "Please pick today or a recent valid date (no future dates).")
                    return redirect("sales")
            except ValueError:
                messages.error(request, "Invalid date format.")
                return redirect("sales")

            count = 0
            skipped_unrealistic = []
            with transaction.atomic():
                for prod in products:
                    raw_qty = request.POST.get(f"tally_qty_{prod.id}", "0").strip()
                    try:
                        qty = int(raw_qty)
                    except ValueError:
                        qty = 0
                    if qty > 500:
                        skipped_unrealistic.append(prod.name)
                        continue
                    if qty > 0:
                        SalesTransaction.objects.create(
                            product=prod,
                            sale_date=parsed_tally_dt,
                            quantity_sold=qty,
                            unit_price=prod.selling_price,
                            source=SalesTransaction.SOURCE_TALLY,
                            recorded_by=request.user,
                        )
                        prod.current_stock = max(0, prod.current_stock - qty)
                        prod.save(update_fields=["current_stock", "updated_at"])
                        StockMovement.objects.create(
                            product=prod,
                            movement_type=StockMovement.TYPE_SALE,
                            quantity_delta=-qty,
                            balance_after=prod.current_stock,
                            reference_note=f"Daily Sales Tally ({parsed_tally_dt})",
                            created_by=request.user,
                        )
                        count += 1
            if skipped_unrealistic:
                messages.warning(
                    request,
                    f"Skipped unusually high quantity (> 500/day) for: {', '.join(skipped_unrealistic[:3])}. Please double-check.",
                )
            if count > 0:
                messages.success(request, f"Saved today's sales for {count} product(s). Restock alerts updated!")
            elif not skipped_unrealistic:
                messages.warning(request, "Type at least 1 unit sold before saving.")
            return redirect("sales")

        if action == "shelf_count":
            count_date_str = request.POST.get("shelf_date") or str(today)
            try:
                parsed_shelf_dt = datetime.strptime(count_date_str, "%Y-%m-%d").date()
                if parsed_shelf_dt > today or parsed_shelf_dt < today - timedelta(days=1095):
                    messages.error(request, "Please pick today or a recent valid date (no future dates).")
                    return redirect("sales")
            except ValueError:
                messages.error(request, "Invalid date format.")
                return redirect("sales")

            updated_count = 0
            total_units_sold = 0
            higher_skipped = []
            with transaction.atomic():
                for prod in products:
                    raw_rem = request.POST.get(f"shelf_rem_{prod.id}", "").strip()
                    if raw_rem == "":
                        continue
                    try:
                        remaining = int(raw_rem)
                    except ValueError:
                        continue
                    if remaining < 0:
                        continue
                    if remaining > prod.current_stock:
                        higher_skipped.append(prod.name)
                        continue
                    sold_qty = prod.current_stock - remaining
                    if sold_qty > 500:
                        continue
                    if sold_qty > 0:
                        SalesTransaction.objects.create(
                            product=prod,
                            sale_date=parsed_shelf_dt,
                            quantity_sold=sold_qty,
                            unit_price=prod.selling_price,
                            source=SalesTransaction.SOURCE_TALLY,
                            recorded_by=request.user,
                        )
                        prod.current_stock = remaining
                        prod.save(update_fields=["current_stock", "updated_at"])
                        StockMovement.objects.create(
                            product=prod,
                            movement_type=StockMovement.TYPE_SALE,
                            quantity_delta=-sold_qty,
                            balance_after=prod.current_stock,
                            reference_note=f"Shelf Count ({parsed_shelf_dt})",
                            created_by=request.user,
                        )
                        updated_count += 1
                        total_units_sold += sold_qty
            if higher_skipped:
                messages.warning(
                    request,
                    f"Skipped {', '.join(higher_skipped[:3])} (remaining count was higher than current stock — use My Products → Update Stock to add deliveries).",
                )
            if updated_count > 0:
                messages.success(
                    request,
                    f"Shelf count saved! Automatically recorded {total_units_sold} total sold across {updated_count} product(s).",
                )
            elif not higher_skipped:
                messages.warning(
                    request,
                    "No sales detected — enter a lower remaining count than current stock for any items that sold today.",
                )
            return redirect("sales")

        if action == "csv_import":
            uploaded = request.FILES.get("csv_file")
            if not uploaded:
                messages.error(request, "Please select a .csv file to upload.")
            else:
                result = import_sales_csv_file(uploaded, request.user)
                if result["imported"] > 0:
                    messages.success(
                        request,
                        f"Imported {result['imported']} sales records from {uploaded.name} ({result['skipped']} skipped).",
                    )
                else:
                    err_hint = "; ".join(result["errors"]) if result["errors"] else "No matching SKUs found."
                    messages.error(request, f"CSV import failed: {err_hint}")
            return redirect("sales")

    q = request.GET.get("q", "").strip()
    txns = SalesTransaction.objects.select_related("product").filter(is_voided=False)
    if q:
        txns = txns.filter(
            Q(product__sku__icontains=q)
            | Q(product__name__icontains=q)
            | Q(sale_date__icontains=q)
        )

    return render(
        request,
        "dss/sales.html",
        {
            "active_nav": "sales",
            "page_title": "Daily Sales",
            "page_subtitle": "Type what sold today or upload a sales file from Excel",
            "products": products,
            "today": today.isoformat(),
            "transactions": txns[:75],
            "batches": CsvImportBatch.objects.all()[:5],
            "search_query": q,
        },
    )


@owner_required
def void_sale_view(request, sale_id):
    if request.method == "POST":
        tx = get_object_or_404(SalesTransaction, pk=sale_id, is_voided=False)
        with transaction.atomic():
            tx.is_voided = True
            tx.save(update_fields=["is_voided"])
            prod = tx.product
            prod.current_stock += tx.quantity_sold
            prod.save(update_fields=["current_stock", "updated_at"])
            StockMovement.objects.create(
                product=prod,
                movement_type=StockMovement.TYPE_VOID_RETURN,
                quantity_delta=tx.quantity_sold,
                balance_after=prod.current_stock,
                reference_note=f"Voided Sales Record #{tx.id}",
                created_by=request.user,
            )
        messages.warning(request, f"Voided transaction #{tx.id} and returned +{tx.quantity_sold} units to {prod.sku}.")
    return redirect("sales")


@login_required
def download_sample_csv(request):
    today = timezone.localdate().isoformat()
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="retailai_sales_template.csv"'
    writer = csv.writer(resp)
    writer.writerow(["date", "sku", "quantity"])
    writer.writerow([today, "SKU-101", 8])
    writer.writerow([today, "SKU-104", 5])
    writer.writerow([today, "SKU-112", 7])
    writer.writerow([today, "SKU-208", 3])
    return resp


@login_required
def export_sales_csv(request):
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="retailai_sales_history.csv"'
    writer = csv.writer(resp)
    writer.writerow(["id", "date", "sku", "product_name", "quantity", "unit_price", "total_amount", "source"])
    for tx in SalesTransaction.objects.select_related("product").filter(is_voided=False):
        writer.writerow(
            [tx.id, tx.sale_date, tx.product.sku, tx.product.name, tx.quantity_sold, tx.unit_price, tx.total_amount, tx.get_source_display()]
        )
    return resp


@login_required
def inventory_view(request):
    store = StoreProfile.get_solo()
    analytics = compute_store_analytics(store)

    if request.method == "POST":
        if not user_is_owner(request.user):
            messages.error(request, "Only the Business Owner can modify products or adjust stock.")
            return redirect("inventory")

        action = request.POST.get("action")
        if action == "create_product":
            form = ProductForm(request.POST)
            if form.is_valid():
                prod = form.save()
                StockMovement.objects.create(
                    product=prod,
                    movement_type=StockMovement.TYPE_ADJUST_IN,
                    quantity_delta=prod.current_stock,
                    balance_after=prod.current_stock,
                    reference_note="Initial SKU creation",
                    created_by=request.user,
                )
                messages.success(request, f"Added product {prod.sku} — {prod.name}.")
            else:
                messages.error(request, f"Could not add product: {form.errors.as_text()}")
            return redirect("inventory")

        if action == "edit_product":
            prod = get_object_or_404(Product, pk=request.POST.get("product_id"))
            form = ProductForm(request.POST, instance=prod)
            if form.is_valid():
                form.save()
                messages.success(request, f"Updated product {prod.sku} — {prod.name}.")
            else:
                messages.error(request, f"Could not update product: {form.errors.as_text()}")
            return redirect("inventory")

        if action == "adjust_stock":
            prod = get_object_or_404(Product, pk=request.POST.get("product_id"))
            adj_type = request.POST.get("adj_type")
            qty = max(0, int(request.POST.get("adj_qty", "0")))
            note = request.POST.get("adj_note", "").strip() or "Manual inventory adjustment"
            prev = prod.current_stock

            if adj_type == "add":
                prod.current_stock += qty
                delta = qty
                mtype = StockMovement.TYPE_ADJUST_IN
            elif adj_type == "sub":
                prod.current_stock = max(0, prod.current_stock - qty)
                delta = prod.current_stock - prev
                mtype = StockMovement.TYPE_ADJUST_OUT
            else:
                prod.current_stock = qty
                delta = qty - prev
                mtype = StockMovement.TYPE_ADJUST_IN if delta >= 0 else StockMovement.TYPE_ADJUST_OUT

            prod.save(update_fields=["current_stock", "updated_at"])
            StockMovement.objects.create(
                product=prod,
                movement_type=mtype,
                quantity_delta=delta,
                balance_after=prod.current_stock,
                reference_note=note,
                created_by=request.user,
            )
            messages.success(request, f"Stock updated for {prod.sku}: {prev} → {prod.current_stock} units.")
            return redirect("inventory")

        if action == "update_price":
            prod = get_object_or_404(Product, pk=request.POST.get("product_id"))
            ok, err, summary = _apply_product_price_update(
                prod,
                request.POST.get("unit_cost"),
                request.POST.get("selling_price"),
            )
            if ok:
                messages.success(request, summary)
            else:
                messages.error(request, err)
            return redirect("inventory")

        if action == "delete_product":
            prod = get_object_or_404(Product, pk=request.POST.get("product_id"))
            prod.is_active = False
            prod.save(update_fields=["is_active"])
            messages.warning(request, f"Archived product {prod.sku} — {prod.name}.")
            return redirect("inventory")

    tier_filter = request.GET.get("tier", "ALL")
    cat_filter = request.GET.get("category", "ALL")
    q = request.GET.get("q", "").strip().lower()

    items = analytics["products"]
    if tier_filter in ("A", "B", "C"):
        items = [r for r in items if r["abc_tier"] == tier_filter]
    elif tier_filter == "LOW":
        items = [r for r in items if r["status"] in ("Critical", "Low")]
    elif tier_filter == "OVERSTOCK":
        items = [r for r in items if r["status"] == "Overstock"]

    if cat_filter != "ALL":
        items = [r for r in items if r["category"] == cat_filter]
    if q:
        items = [r for r in items if q in r["name"].lower() or q in r["sku"].lower()]

    categories = [c[0] for c in Product.CATEGORY_CHOICES]
    suppliers = Supplier.objects.filter(is_active=True)

    return render(
        request,
        "dss/inventory.html",
        {
            "active_nav": "inventory",
            "page_title": "My Products & Stocks",
            "page_subtitle": "Check how many items are left and manage your store's product list",
            "analytics": analytics,
            "items": items,
            "categories": categories,
            "suppliers": suppliers,
            "tier_filter": tier_filter,
            "cat_filter": cat_filter,
            "search_query": request.GET.get("q", ""),
        },
    )


def _apply_product_price_update(prod, raw_cost, raw_price):
    """Validates and updates a product's supplier cost and selling price."""
    try:
        new_cost = Decimal(str(raw_cost).strip()).quantize(Decimal("0.01"))
        new_price = Decimal(str(raw_price).strip()).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError, TypeError):
        return False, "Please enter valid peso amounts for cost and selling price.", ""

    if new_cost <= Decimal("0") or new_cost > Decimal("50000"):
        return False, "Supplier cost must be between ₱0.01 and ₱50,000.", ""
    if new_price <= Decimal("0") or new_price > Decimal("100000"):
        return False, "Selling price must be between ₱0.01 and ₱100,000.", ""
    if new_price < new_cost:
        return (
            False,
            f"Selling price (₱{new_price:,.2f}) cannot be lower than supplier cost (₱{new_cost:,.2f}).",
            "",
        )

    prod.unit_cost = new_cost
    prod.selling_price = new_price
    prod.save(update_fields=["unit_cost", "selling_price", "updated_at"])

    profit = new_price - new_cost
    margin = round((float(profit) / float(new_price)) * 100.0, 1) if new_price > 0 else 0.0
    summary = (
        f"Updated price for {prod.name}: Cost ₱{new_cost:,.2f} • "
        f"Sell ₱{new_price:,.2f} (+₱{profit:,.2f} / {margin}% margin)."
    )
    return True, "", summary


@owner_required
def update_product_price_view(request, product_id):
    if request.method != "POST":
        return redirect("inventory")

    prod = get_object_or_404(Product, pk=product_id, is_active=True)
    ok, err, summary = _apply_product_price_update(
        prod,
        request.POST.get("unit_cost"),
        request.POST.get("selling_price"),
    )
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if is_ajax:
        if not ok:
            return JsonResponse({"ok": False, "error": err}, status=400)
        profit = prod.selling_price - prod.unit_cost
        margin = round((float(profit) / float(prod.selling_price)) * 100.0, 1) if prod.selling_price > 0 else 0.0
        return JsonResponse(
            {
                "ok": True,
                "product_id": prod.id,
                "unit_cost": f"{prod.unit_cost:.2f}",
                "selling_price": f"{prod.selling_price:.2f}",
                "profit_per_unit": f"{profit:.2f}",
                "margin_pct": margin,
                "message": summary,
            }
        )

    if ok:
        messages.success(request, summary)
    else:
        messages.error(request, err)
    return redirect("inventory")


@login_required
def analytics_view(request):
    store = StoreProfile.get_solo()
    selected_sku = request.GET.get("sku", "ALL")
    selected_window = int(request.GET.get("window", store.ma_window_days))
    selected_days = int(request.GET.get("days", 14))
    if selected_days not in (14, 30, 60):
        selected_days = 14

    analytics = compute_store_analytics(
        store, window_override=selected_window, chart_days=selected_days
    )

    chart_payload = analytics["agg_chart"]
    chart_title = "Whole Store Daily Sales (in Pesos ₱)"
    forecast_summary = chart_payload.get("forecast_summary", "")
    if selected_sku != "ALL":
        match = next((r for r in analytics["products"] if r["sku"] == selected_sku), None)
        if match:
            chart_title = f"{match['name']} (in {match['unit_label']})"
            hist_len = len(analytics["dates_14"])
            unit_lbl = match["unit_label"]
            occ_map = analytics["occasion_map"]

            abs_t = abs(int(round(match["trend_pct"])))
            if match["trend_label"] == "Rising":
                base_why = f"Recent {selected_window}-day pace + upward trend (sales up +{abs_t}%)"
                summary_trend = f"sales are trending up (+{abs_t}% recently)"
            elif match["trend_label"] == "Declining":
                base_why = f"Recent {selected_window}-day pace trimmed for slower demand (−{abs_t}%)"
                summary_trend = f"sales slowed slightly (−{abs_t}% recently)"
            else:
                base_why = f"Steady demand based on your last {selected_window} days ({match['pace_text']})"
                summary_trend = f"steady demand based on your recent {selected_window}-day pace"

            future_vals = []
            prod_reasons = []
            for fd in analytics["future_dates"]:
                occ = occ_map.get(fd)
                occ_mult = occ.multiplier if occ else 1.0
                future_vals.append(round(match["forecast_7d_val"] * occ_mult, 1))
                parts = [base_why]
                if occ:
                    if occ.multiplier != 1.0:
                        parts.append(f"🎉 Special occasion: {occ.name} ({occ.impact_pct_label})")
                    else:
                        parts.append(f"🎉 Special occasion: {occ.name}")
                if fd.weekday() in (5, 6):
                    parts.append("Weekend — store traffic is usually busier")
                if fd.day in (15, 16, 30, 31, 1):
                    parts.append("Near payday — expect extra walk-in buyers")
                if match["spikes_smoothed"] > 0:
                    parts.append("Unusual bulk spike was smoothed out")
                prod_reasons.append(" • ".join(parts))

            est_7d_units = int(round(sum(future_vals)))
            forecast_summary = (
                f"Estimated total: about {est_7d_units} {unit_lbl} over the next 7 days — "
                f"{summary_trend}. Hover any purple dot to see that day's reason."
            )
            chart_payload = {
                "mode": "units",
                "unit": unit_lbl,
                "labels": analytics["dates_14"] + analytics["future_labels"],
                "full_labels": analytics["full_date_labels"],
                "actual": match["series"] + [None] * 7,
                "ma": match["ma_series"] + [None] * 7,
                "estimated_past": match["est_series"] + [None] * 7,
                "forecast": [None] * (hist_len - 1) + [match["est_series"][-1]] + future_vals,
                "forecast_reasons": [None] * hist_len + prod_reasons,
                "occasions": analytics["chart_occasions"],
                "forecast_summary": forecast_summary,
            }

    return render(
        request,
        "dss/analytics.html",
        {
            "active_nav": "analytics",
            "page_title": "Sales Trends, Profit & Best-Sellers",
            "page_subtitle": "See your profit, busiest shopping days, payday boosts, and what sells fastest",
            "analytics": analytics,
            "selected_sku": selected_sku,
            "selected_window": selected_window,
            "selected_days": selected_days,
            "chart_title": chart_title,
            "forecast_summary": forecast_summary,
            "chart_json": json.dumps(chart_payload),
            "dow_json": json.dumps(analytics["dow_chart"]),
            "abc_json": json.dumps(
                {
                    "labels": [t["label"] for t in analytics["abc_summary"]],
                    "revenues": [t["revenue"] for t in analytics["abc_summary"]],
                    "shares": [t["share"] for t in analytics["abc_summary"]],
                }
            ),
        },
    )


@login_required
def notifications_view(request):
    """Unified Restock & Alerts hub (merges Low-Stock Alerts directly with What to Buy Today)."""
    return replenishment_view(request)


@login_required
def replenishment_view(request):
    store = StoreProfile.get_solo()

    if request.method == "POST":
        if not user_is_owner(request.user):
            messages.error(request, "Only the Business Owner can adjust AI parameters or manage Purchase Orders.")
            return redirect("replenishment")

        action = request.POST.get("action")
        if action == "update_ai_config":
            try:
                ma_win = int(request.POST.get("ma_window_days", 7))
                svc_z = Decimal(str(request.POST.get("service_level_z", "1.65")).strip())
                cov_days = int(request.POST.get("coverage_days", 7))
            except (InvalidOperation, ValueError, TypeError):
                messages.error(request, "Invalid restock rule values. Please pick from the dropdown options.")
                return redirect("replenishment")

            if ma_win not in (3, 7, 14, 30):
                ma_win = 7
            if svc_z not in (Decimal("1.28"), Decimal("1.65"), Decimal("2.05")):
                svc_z = Decimal("1.65")
            if cov_days < 1 or cov_days > 30:
                messages.error(request, "Days of stock to buy must be between 1 and 30 days.")
                return redirect("replenishment")

            store.ma_window_days = ma_win
            store.service_level_z = svc_z
            store.coverage_days = cov_days
            store.save()
            messages.success(
                request,
                f"Restock rules saved! Now using the last {store.ma_window_days} days of sales and buying enough stock for {store.coverage_days} days.",
            )
            return redirect("replenishment")

        if action == "generate_po":
            analytics = compute_store_analytics(store)
            selected_ids = request.POST.getlist("product_ids")
            if selected_ids:
                chosen = [
                    r for r in analytics["products"]
                    if str(r["id"]) in selected_ids and r["recommended_qty"] > 0
                ]
            else:
                chosen = [r for r in analytics["products"] if r["recommended_qty"] > 0]

            if not chosen:
                messages.warning(request, "No products currently require restocking.")
                return redirect("replenishment")

            # Group selected items by supplier so each supplier gets its own clean Shopping List
            grouped_by_supplier = {}
            for r in chosen:
                s_key = r["supplier"] or "General Supplier"
                grouped_by_supplier.setdefault(s_key, []).append(r)

            created_pos = []
            with transaction.atomic():
                year_prefix = f"PO-{timezone.localdate().year}-"
                existing_nums = list(
                    PurchaseOrder.objects.filter(po_number__startswith=year_prefix).values_list("po_number", flat=True)
                )
                max_seq = 0
                for num in existing_nums:
                    tail = num.replace(year_prefix, "")
                    if tail.isdigit():
                        max_seq = max(max_seq, int(tail))
                next_seq = max_seq + 1
                for s_name, group_items in grouped_by_supplier.items():
                    po_num = f"{year_prefix}{next_seq:04d}"
                    while PurchaseOrder.objects.filter(po_number=po_num).exists():
                        next_seq += 1
                        po_num = f"{year_prefix}{next_seq:04d}"
                    next_seq += 1
                    first_prod = group_items[0]["product"]
                    po = PurchaseOrder.objects.create(
                        po_number=po_num,
                        supplier=first_prod.supplier,
                        supplier_name=s_name,
                        order_date=timezone.localdate(),
                        status=PurchaseOrder.STATUS_PENDING,
                        created_by=request.user,
                    )
                    total = Decimal("0.00")
                    for r in group_items:
                        order_qty = r["recommended_qty"]
                        sub = Decimal(order_qty) * r["product"].unit_cost
                        PurchaseOrderItem.objects.create(
                            purchase_order=po,
                            product=r["product"],
                            quantity_ordered=order_qty,
                            unit_cost=r["product"].unit_cost,
                            subtotal=sub,
                        )
                        total += sub
                    po.total_estimated_cost = total
                    po.save(update_fields=["total_estimated_cost"])
                    created_pos.append(po)

            if len(created_pos) == 1:
                messages.success(
                    request,
                    f"Saved Supplier Order {created_pos[0].po_number} for {created_pos[0].supplier_name} ({len(chosen)} item(s)).",
                )
            else:
                messages.success(
                    request,
                    f"Saved {len(created_pos)} supplier orders ({', '.join(p.po_number for p in created_pos)}) grouped by supplier.",
                )
            return redirect("replenishment")

        if action == "receive_po":
            po = get_object_or_404(PurchaseOrder, pk=request.POST.get("po_id"))
            if po.status == PurchaseOrder.STATUS_PENDING:
                created_report = None
                with transaction.atomic():
                    total_received_cost = Decimal("0.00")
                    total_units_added = 0
                    short_notes = []
                    margin_warnings = []
                    has_discrepancy = False
                    variance_qty = 0
                    variance_value = Decimal("0.00")

                    for item in po.items.select_related("product"):
                        prod = item.product
                        raw_recv = request.POST.get(f"recv_qty_{item.id}")
                        try:
                            recv_qty = max(0, min(5000, int(raw_recv))) if raw_recv is not None and raw_recv.strip() != "" else item.quantity_ordered
                        except ValueError:
                            recv_qty = item.quantity_ordered

                        raw_cost = request.POST.get(f"recv_cost_{item.id}")
                        new_cost = item.unit_cost
                        if raw_cost is not None and raw_cost.strip() != "":
                            try:
                                parsed_cost = Decimal(raw_cost.strip())
                                if Decimal("0") < parsed_cost <= Decimal("50000"):
                                    new_cost = parsed_cost
                            except Exception:
                                pass

                        cost_changed = new_cost != prod.unit_cost
                        item.quantity_received = recv_qty
                        item.unit_cost = new_cost
                        item.save()
                        total_received_cost += item.subtotal
                        total_units_added += recv_qty

                        item_diff = recv_qty - item.quantity_ordered
                        if item_diff != 0:
                            has_discrepancy = True
                            variance_qty += item_diff
                            variance_value += Decimal(item_diff) * new_cost

                        if recv_qty > 0:
                            prod.current_stock += recv_qty
                            update_fields = ["current_stock", "updated_at"]
                            if cost_changed:
                                prod.unit_cost = new_cost
                                update_fields.append("unit_cost")
                                if new_cost > prod.selling_price:
                                    margin_warnings.append(
                                        f"{prod.name} (new cost ₱{new_cost:,.2f} > selling price ₱{prod.selling_price:,.2f})"
                                    )
                            prod.save(update_fields=update_fields)
                            ref = f"Received {po.po_number}"
                            if item_diff != 0:
                                tag = "short delivery" if item_diff < 0 else "over-delivery"
                                ref += f" ({tag}: {recv_qty} of {item.quantity_ordered})"
                                short_notes.append(f"{prod.name}: {recv_qty}/{item.quantity_ordered}")
                            StockMovement.objects.create(
                                product=prod,
                                movement_type=StockMovement.TYPE_RESTOCK_PO,
                                quantity_delta=recv_qty,
                                balance_after=prod.current_stock,
                                reference_note=ref,
                                created_by=request.user,
                            )
                        elif item_diff != 0:
                            short_notes.append(f"{prod.name}: 0/{item.quantity_ordered}")

                    po.total_estimated_cost = total_received_cost
                    po.status = PurchaseOrder.STATUS_RECEIVED
                    po.received_at = timezone.now()
                    po.save(update_fields=["total_estimated_cost", "status", "received_at"])

                    if has_discrepancy:
                        dr_prefix = f"DR-{timezone.localdate().year}-"
                        existing_dr = list(
                            DeliveryDiscrepancyReport.objects.filter(
                                report_number__startswith=dr_prefix
                            ).values_list("report_number", flat=True)
                        )
                        max_dr = 0
                        for num in existing_dr:
                            tail = num.replace(dr_prefix, "")
                            if tail.isdigit():
                                max_dr = max(max_dr, int(tail))
                        dr_seq = max_dr + 1
                        dr_num = f"{dr_prefix}{dr_seq:04d}"
                        while DeliveryDiscrepancyReport.objects.filter(report_number=dr_num).exists():
                            dr_seq += 1
                            dr_num = f"{dr_prefix}{dr_seq:04d}"

                        valid_reasons = {c[0] for c in DeliveryDiscrepancyReport.REASON_CHOICES}
                        reason = (request.POST.get("discrepancy_reason") or "").strip()
                        if reason not in valid_reasons:
                            reason = (
                                DeliveryDiscrepancyReport.REASON_OVER
                                if variance_qty > 0
                                else DeliveryDiscrepancyReport.REASON_SHORT
                            )
                        notes = (request.POST.get("discrepancy_notes") or "").strip()[:300]

                        created_report = DeliveryDiscrepancyReport.objects.create(
                            report_number=dr_num,
                            purchase_order=po,
                            supplier=po.supplier,
                            reason=reason,
                            notes=notes,
                            variance_qty=variance_qty,
                            variance_value=variance_value,
                            status=DeliveryDiscrepancyReport.STATUS_OPEN,
                            reported_by=request.user,
                        )

                if created_report:
                    sign = "+" if created_report.variance_qty > 0 else ""
                    val_abs = abs(created_report.variance_value)
                    messages.warning(
                        request,
                        f"Received {po.po_number} ({total_units_added} units added) — Delivery Discrepancy Report {created_report.report_number} issued ({sign}{created_report.variance_qty} units • ₱{val_abs:,.2f} difference).",
                    )
                else:
                    messages.success(
                        request,
                        f"Marked {po.po_number} as Delivered! {total_units_added} units added to your stock.",
                    )
                if margin_warnings:
                    messages.warning(
                        request,
                        f"Heads up — supplier cost rose above your selling price for: {', '.join(margin_warnings)}. Update selling price in My Products & Stocks.",
                    )
            return redirect("replenishment")

        if action == "resolve_discrepancy":
            report = get_object_or_404(
                DeliveryDiscrepancyReport.objects.select_related("purchase_order"),
                pk=request.POST.get("report_id"),
            )
            if report.status == DeliveryDiscrepancyReport.STATUS_OPEN:
                resolution_type = (request.POST.get("resolution_type") or "credited").strip()
                res_note = (request.POST.get("resolution_note") or "").strip()[:250]
                added_balance = 0

                with transaction.atomic():
                    if resolution_type == "balance_delivered":
                        for item in report.purchase_order.items.select_related("product"):
                            received = item.quantity_received if item.quantity_received is not None else item.quantity_ordered
                            missing = max(0, item.quantity_ordered - received)
                            if missing > 0:
                                prod = item.product
                                prod.current_stock += missing
                                prod.save(update_fields=["current_stock", "updated_at"])
                                item.quantity_received = item.quantity_ordered
                                item.save()
                                StockMovement.objects.create(
                                    product=prod,
                                    movement_type=StockMovement.TYPE_RESTOCK_PO,
                                    quantity_delta=missing,
                                    balance_after=prod.current_stock,
                                    reference_note=f"Balance delivered ({report.report_number} / {report.purchase_order.po_number})",
                                    created_by=request.user,
                                )
                                added_balance += missing
                        if added_balance > 0:
                            po = report.purchase_order
                            po.total_estimated_cost = sum(
                                (it.subtotal for it in po.items.all()), Decimal("0.00")
                            )
                            po.save(update_fields=["total_estimated_cost"])
                        default_note = f"Supplier delivered remaining balance (+{added_balance} units added to stock)."
                    elif resolution_type == "accepted":
                        default_note = "Accepted short/adjusted delivery as final."
                    else:
                        default_note = "Supplier refunded or credited the difference."

                    report.status = DeliveryDiscrepancyReport.STATUS_RESOLVED
                    report.resolution_note = res_note or default_note
                    report.resolved_at = timezone.now()
                    report.save(update_fields=["status", "resolution_note", "resolved_at"])

                if added_balance > 0:
                    messages.success(
                        request,
                        f"Resolved {report.report_number} and added +{added_balance} remaining units to stock.",
                    )
                else:
                    messages.success(
                        request,
                        f"Marked Discrepancy Report {report.report_number} as Resolved.",
                    )
            return redirect("replenishment")

        if action == "cancel_po":
            po = get_object_or_404(PurchaseOrder, pk=request.POST.get("po_id"))
            if po.status == PurchaseOrder.STATUS_PENDING:
                po.status = PurchaseOrder.STATUS_CANCELLED
                po.save(update_fields=["status"])
                messages.warning(
                    request,
                    f"Cancelled {po.po_number}. Its items are back in Suggested Items to Buy Today.",
                )
            return redirect("replenishment")

    analytics = compute_store_analytics(store)
    pos = list(
        PurchaseOrder.objects.select_related("supplier", "discrepancy_report")
        .prefetch_related("items__product")
        .all()
    )

    today_dt = timezone.localdate()
    po_receive_map = {}
    open_discrepancy_count = 0
    for po in pos:
        lead_days = (
            po.supplier.default_lead_time_days
            if po.supplier
            else max((it.product.lead_time_days for it in po.items.all()), default=2)
        )
        po.expected_date = po.order_date + timedelta(days=lead_days)
        po.is_overdue = po.status == PurchaseOrder.STATUS_PENDING and today_dt > po.expected_date
        try:
            po.report_obj = po.discrepancy_report
        except DeliveryDiscrepancyReport.DoesNotExist:
            po.report_obj = None
        if po.report_obj and po.report_obj.status == DeliveryDiscrepancyReport.STATUS_OPEN:
            open_discrepancy_count += 1

        if po.status == PurchaseOrder.STATUS_PENDING:
            po_receive_map[str(po.id)] = {
                "po_number": po.po_number,
                "supplier_name": po.supplier_name or (po.supplier.name if po.supplier else "General Supplier"),
                "items": [
                    {
                        "item_id": it.id,
                        "name": it.product.name,
                        "unit_label": it.product.unit_label,
                        "quantity_ordered": it.quantity_ordered,
                        "unit_cost": f"{it.unit_cost:.2f}",
                    }
                    for it in po.items.all()
                ],
            }

    active_tab = request.GET.get("tab", "buy")
    if active_tab not in ("buy", "on_order", "overstock", "all"):
        active_tab = "buy"
    selected_supplier = request.GET.get("supplier", "ALL")

    buy_items = [r for r in analytics["products"] if r["recommended_qty"] > 0]
    on_order_items = [r for r in analytics["products"] if r["status"] == "On Order"]
    overstock_items = [r for r in analytics["products"] if r["status"] == "Overstock"]

    contact_supplier_map = {
        str(r["id"]): {
            "product_id": r["id"],
            "product_name": r["name"],
            "sku": r["sku"],
            "recommended_qty": r["recommended_qty"],
            "unit_label": r["unit_label"],
            "est_order_cost": f"{r['est_order_cost']:,.2f}",
            "est_order_cost_num": r["est_order_cost"],
            "est_order_revenue_num": r["est_order_revenue"],
            "est_order_profit": f"{r['est_order_profit']:,.2f}",
            "est_order_profit_num": r["est_order_profit"],
            "supplier_name": r["supplier"] or "General Supplier",
            "contact_person": r["supplier_contact_person"] or "",
            "contact_number": r["supplier_contact"] or "",
            "notes": r["supplier_notes"] or "",
            "lead_time": r["lead_time"],
        }
        for r in buy_items
    }

    if active_tab == "buy":
        displayed_products = buy_items
    elif active_tab == "on_order":
        displayed_products = on_order_items
    elif active_tab == "overstock":
        displayed_products = overstock_items
    else:
        displayed_products = analytics["products"]

    if selected_supplier != "ALL":
        displayed_products = [
            r
            for r in displayed_products
            if str(r["supplier_id"] or "") == selected_supplier or r["supplier"] == selected_supplier
        ]

    visible_buy_items = [r for r in displayed_products if r["recommended_qty"] > 0]
    visible_buy_total = round(sum(r["est_order_cost"] for r in visible_buy_items), 2)
    visible_buy_revenue = round(sum(r["est_order_revenue"] for r in visible_buy_items), 2)
    visible_buy_profit = round(sum(r["est_order_profit"] for r in visible_buy_items), 2)
    active_suppliers = Supplier.objects.filter(is_active=True)

    return render(
        request,
        "dss/replenishment.html",
        {
            "active_nav": "replenishment",
            "page_title": "Restock & Low-Stock Alerts",
            "page_subtitle": "Review demand-based restock recommendations, contact your supplier, and see expected profit",
            "analytics": analytics,
            "displayed_products": displayed_products,
            "active_tab": active_tab,
            "selected_supplier": selected_supplier,
            "suppliers": active_suppliers,
            "buy_count": len(buy_items),
            "visible_buy_count": len(visible_buy_items),
            "visible_buy_total": visible_buy_total,
            "visible_buy_revenue": visible_buy_revenue,
            "visible_buy_profit": visible_buy_profit,
            "on_order_count": len(on_order_items),
            "overstock_count": len(overstock_items),
            "purchase_orders": pos,
            "open_discrepancy_count": open_discrepancy_count,
            "discrepancy_reasons": DeliveryDiscrepancyReport.REASON_CHOICES,
            "po_receive_map_json": json.dumps(po_receive_map),
            "contact_supplier_map_json": json.dumps(contact_supplier_map),
        },
    )


@login_required
def inspect_ai_json(request, product_id):
    """Returns JSON step-by-step math breakdown for the Explainable AI modal."""
    store = StoreProfile.get_solo()
    analytics = compute_store_analytics(store)
    rec = next((r for r in analytics["products"] if r["id"] == product_id), None)
    if not rec:
        return JsonResponse({"error": "Product not found"}, status=404)

    return JsonResponse(
        {
            "sku": rec["sku"],
            "name": rec["name"],
            "unit_label": rec["unit_label"],
            "history_days": rec["history_days"],
            "confidence_level": rec["confidence_level"],
            "confidence_label": rec["confidence_label"],
            "spikes_smoothed": rec["spikes_smoothed"],
            "abc_tier": rec["abc_tier"],
            "movement": rec["movement"],
            "revenue_share": rec["revenue_share"],
            "status": rec["status"],
            "stock": rec["stock"],
            "lead_time": rec["lead_time"],
            "ma_window": analytics["ma_window"],
            "service_z": analytics["service_z"],
            "coverage_days": analytics["coverage_days"],
            "ma_daily": rec["ma_daily"],
            "prior_ma": rec["prior_ma"],
            "trend_pct": rec["trend_pct"],
            "trend_label": rec["trend_label"],
            "demand_during_lead": rec["demand_during_lead"],
            "safety_stock": rec["safety_stock"],
            "service_target_pct": rec["service_target_pct"],
            "rop": rec["rop"],
            "coverage_need": rec["coverage_need"],
            "occasion_extra_qty": rec["occasion_extra_qty"],
            "occasion_names": rec["occasion_names"],
            "expected_stock_on_arrival": rec["expected_stock_on_arrival"],
            "pending_po_qty": rec["pending_po_qty"],
            "target_stock": rec["target_stock"],
            "days_left": rec["days_left"],
            "days_left_text": rec["days_left_text"],
            "pace_text": rec["pace_text"],
            "recommended_qty": rec["recommended_qty"],
            "est_order_cost": rec["est_order_cost"] if user_is_owner(request.user) else None,
            "explanation": rec["explanation"],
        }
    )


@login_required
def po_print_view(request, po_id):
    po = get_object_or_404(
        PurchaseOrder.objects.select_related("supplier").prefetch_related("items__product"),
        pk=po_id,
    )
    return render(
        request,
        "dss/po_print.html",
        {"po": po, "store": StoreProfile.get_solo()},
    )


@login_required
def discrepancy_report_view(request, po_id):
    po = get_object_or_404(
        PurchaseOrder.objects.select_related("supplier", "discrepancy_report").prefetch_related("items__product"),
        pk=po_id,
    )
    report = get_object_or_404(DeliveryDiscrepancyReport, purchase_order=po)
    item_rows = []
    for it in po.items.all():
        received = it.quantity_received if it.quantity_received is not None else it.quantity_ordered
        diff = received - it.quantity_ordered
        item_rows.append(
            {
                "product": it.product,
                "ordered": it.quantity_ordered,
                "received": received,
                "diff": diff,
                "unit_cost": it.unit_cost,
                "diff_value": Decimal(diff) * it.unit_cost,
                "has_diff": diff != 0,
            }
        )
    return render(
        request,
        "dss/discrepancy_report.html",
        {
            "po": po,
            "report": report,
            "item_rows": item_rows,
            "store": StoreProfile.get_solo(),
        },
    )


@owner_required
def suppliers_view(request):
    store = StoreProfile.get_solo()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add_supplier":
            name = (request.POST.get("name") or "").strip()
            existing = Supplier.objects.filter(name__iexact=name).first() if name else None
            if existing:
                form = SupplierForm(request.POST, instance=existing)
                if form.is_valid():
                    supp = form.save(commit=False)
                    supp.is_active = True
                    supp.save()
                    messages.success(request, f"Updated supplier '{supp.name}'.")
                else:
                    messages.error(request, "Please check the supplier details and try again.")
            else:
                form = SupplierForm(request.POST)
                if form.is_valid():
                    supp = form.save()
                    messages.success(request, f"Added supplier '{supp.name}'.")
                else:
                    messages.error(request, f"Could not save supplier: {form.errors.as_text()}")
            return redirect("suppliers")

        if action == "edit_supplier":
            supp = get_object_or_404(Supplier, pk=request.POST.get("supplier_id"))
            form = SupplierForm(request.POST, instance=supp)
            if form.is_valid():
                supp = form.save()
                # Keep linked products' cached supplier_name synced if renamed
                Product.objects.filter(supplier=supp).update(supplier_name=supp.name)
                messages.success(request, f"Saved changes for '{supp.name}'.")
            else:
                messages.error(request, f"Could not update supplier: {form.errors.as_text()}")
            return redirect("suppliers")

        if action == "delete_supplier":
            supp = get_object_or_404(Supplier, pk=request.POST.get("supplier_id"))
            supp.is_active = False
            supp.save(update_fields=["is_active"])
            messages.warning(request, f"Removed supplier '{supp.name}' from active list.")
            return redirect("suppliers")

    analytics = compute_store_analytics(store)
    suppliers = list(Supplier.objects.filter(is_active=True))
    all_pos = list(
        PurchaseOrder.objects.exclude(status=PurchaseOrder.STATUS_CANCELLED)
        .select_related("supplier", "discrepancy_report")
    )
    pending_pos = [p for p in all_pos if p.status == PurchaseOrder.STATUS_PENDING]
    received_pos = [p for p in all_pos if p.status == PurchaseOrder.STATUS_RECEIVED]
    all_reports = list(DeliveryDiscrepancyReport.objects.select_related("supplier", "purchase_order"))

    supplier_rows = []
    linked_products_count = 0
    for s in suppliers:
        prods = [r for r in analytics["products"] if r["supplier_id"] == s.id or r["supplier"] == s.name]
        low_prods = [r for r in prods if r["recommended_qty"] > 0]
        s_pending = [p for p in pending_pos if p.supplier_id == s.id or p.supplier_name == s.name]
        s_received = [p for p in received_pos if p.supplier_id == s.id or p.supplier_name == s.name]
        s_reports = [
            rep for rep in all_reports
            if rep.supplier_id == s.id or rep.purchase_order.supplier_name == s.name
        ]
        open_reports = sum(1 for rep in s_reports if rep.status == DeliveryDiscrepancyReport.STATUS_OPEN)

        lead_samples = []
        for p in s_received:
            if p.received_at and p.order_date:
                delta_days = max(1, (timezone.localdate(p.received_at) - p.order_date).days)
                lead_samples.append(delta_days)
        actual_avg_lead = round(sum(lead_samples) / len(lead_samples), 1) if lead_samples else None
        total_spend = round(sum(float(p.total_estimated_cost) for p in s_received), 2)

        linked_products_count += len(prods)
        supplier_rows.append(
            {
                "supplier": s,
                "product_count": len(prods),
                "product_names": ", ".join(r["name"] for r in prods),
                "low_count": len(low_prods),
                "est_restock_cost": round(sum(r["est_order_cost"] for r in low_prods), 2),
                "pending_po_count": len(s_pending),
                "completed_orders": len(s_received),
                "total_spend": total_spend,
                "actual_avg_lead": actual_avg_lead,
                "total_discrepancies": len(s_reports),
                "open_discrepancies": open_reports,
            }
        )

    return render(
        request,
        "dss/suppliers.html",
        {
            "active_nav": "suppliers",
            "page_title": "My Suppliers",
            "page_subtitle": "Manage your local wholesalers, contact numbers, and usual delivery times",
            "supplier_rows": supplier_rows,
            "linked_products_count": linked_products_count,
            "pending_po_count": len(pending_pos),
        },
    )


@owner_required
def settings_view(request):
    store = StoreProfile.get_solo()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "save_store":
            form = StoreProfileForm(request.POST, instance=store)
            if form.is_valid():
                form.save()
                messages.success(request, "Store profile and AI defaults saved.")
            else:
                messages.error(request, "Invalid store profile values.")
            return redirect("settings")

        if action == "add_occasion":
            form = SpecialOccasionForm(request.POST)
            if form.is_valid():
                occ = form.save()
                messages.success(request, f"Saved special occasion '{occ.name}' ({occ.occasion_date}).")
            else:
                messages.error(request, f"Could not save special occasion: {form.errors.as_text()}")
            return redirect("settings")

        if action == "delete_occasion":
            occ = get_object_or_404(SpecialOccasion, pk=request.POST.get("occasion_id"))
            occ_name = occ.name
            occ.delete()
            messages.warning(request, f"Removed special occasion '{occ_name}'.")
            return redirect("settings")

        if action == "submit_iso":
            form = IsoEvaluationForm(request.POST)
            if form.is_valid():
                ev = form.save(commit=False)
                ev.submitted_by = request.user
                ev.save()
                messages.success(request, "Recorded ISO/IEC 25010 pilot evaluation response.")
            return redirect("settings")

    backtest = run_accuracy_backtest(store, holdout_days=30)
    evaluations = IsoEvaluation.objects.all()
    mean_iso = (
        round(sum(e.mean_score for e in evaluations) / len(evaluations), 2)
        if evaluations
        else 0.0
    )

    occasions = SpecialOccasion.objects.all()

    return render(
        request,
        "dss/settings.html",
        {
            "active_nav": "settings",
            "page_title": "Store Settings",
            "page_subtitle": "Update your store details, special holidays, and restocking rules",
            "store_form": StoreProfileForm(instance=store),
            "occasions": occasions,
            "impact_choices": SpecialOccasion.IMPACT_CHOICES,
            "backtest": backtest,
            "evaluations": evaluations,
            "mean_iso": mean_iso,
        },
    )
