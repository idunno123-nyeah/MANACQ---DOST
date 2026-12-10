import io
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from datetime import timedelta
from dss.models import (
    DeliveryDiscrepancyReport,
    Product,
    PurchaseOrder,
    SalesTransaction,
    SpecialOccasion,
    Supplier,
)
from dss.services.analytics import compute_store_analytics
from dss.services.backtest import run_accuracy_backtest


class RetailAiDssSystemTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_store")

    def setUp(self):
        self.owner_client = Client()
        self.owner_client.login(username="owner", password="owner1234")
        self.staff_client = Client()
        self.staff_client.login(username="staff", password="staff1234")

    def test_seeded_dataset_and_analytics_engine(self):
        analytics = compute_store_analytics()
        self.assertEqual(len(analytics["products"]), 25)
        self.assertGreater(analytics["total_revenue"], 0)
        self.assertGreater(analytics["total_profit"], 0)
        self.assertGreater(analytics["overall_margin_pct"], 0)
        self.assertEqual(len(analytics["dow_chart"]["values"]), 7)
        self.assertEqual(analytics["agg_chart"]["mode"], "revenue")
        self.assertEqual(len(analytics["agg_chart"]["forecast"]), 21)
        self.assertGreater(analytics["low_count"], 0)
        tiers = {r["abc_tier"] for r in analytics["products"]}
        self.assertEqual(tiers, {"A", "B", "C"})

        # Verify Fiesta bulk-spike smoothing caught SKU-101's 42-pack spike
        canton = next(r for r in analytics["products"] if r["sku"] == "SKU-101")
        self.assertGreaterEqual(canton["spikes_smoothed"], 1)

        # Verify newly added SKU-250 (5 days history) gets Low/New Item confidence
        tuna = next(r for r in analytics["products"] if r["sku"] == "SKU-250")
        self.assertEqual(tuna["confidence_level"], "Low")

    def test_phase3_accuracy_backtest(self):
        report = run_accuracy_backtest(holdout_days=30)
        self.assertEqual(report["evaluated_skus"], 24)  # Excludes 5-day new SKU-250
        self.assertGreater(report["overall_accuracy"], 80.0)
        self.assertGreater(report["overall_rop_coverage"], 85.0)

    def test_rbac_blocks_staff_from_owner_actions(self):
        # Staff can access dashboard, sales, inventory, analytics, notifications, replenishment
        for route in ["dashboard", "sales", "inventory", "analytics", "notifications", "replenishment"]:
            resp = self.staff_client.get(reverse(route))
            self.assertEqual(resp.status_code, 200)

        # Staff cannot access settings
        resp = self.staff_client.get(reverse("settings"))
        self.assertEqual(resp.status_code, 302)

        # Staff cannot void a sale
        tx = SalesTransaction.objects.first()
        resp = self.staff_client.post(reverse("void_sale", args=[tx.id]))
        self.assertEqual(resp.status_code, 302)
        tx.refresh_from_db()
        self.assertFalse(tx.is_voided)

    def test_manual_sale_and_daily_tally_deduct_stock(self):
        prod = Product.objects.get(sku="SKU-118")
        initial_stock = prod.current_stock
        resp = self.staff_client.post(
            reverse("sales"),
            {
                "action": "manual_sale",
                "product": prod.id,
                "sale_date": timezone.localdate().isoformat(),
                "quantity_sold": 3,
            },
        )
        self.assertEqual(resp.status_code, 302)
        prod.refresh_from_db()
        self.assertEqual(prod.current_stock, initial_stock - 3)

    def test_csv_import_workflow(self):
        prod = Product.objects.get(sku="SKU-130")
        initial_stock = prod.current_stock
        today = timezone.localdate().isoformat()
        csv_content = f"date,sku,quantity\n{today},SKU-130,4\n".encode("utf-8")
        uploaded = SimpleUploadedFile("test_sales.csv", csv_content, content_type="text/csv")

        resp = self.staff_client.post(
            reverse("sales"),
            {"action": "csv_import", "csv_file": uploaded},
        )
        self.assertEqual(resp.status_code, 302)
        prod.refresh_from_db()
        self.assertEqual(prod.current_stock, initial_stock - 4)

        # Duplicate upload of exact same CSV must be blocked (no double deduction)
        uploaded_dup = SimpleUploadedFile("test_sales.csv", csv_content, content_type="text/csv")
        resp2 = self.staff_client.post(
            reverse("sales"),
            {"action": "csv_import", "csv_file": uploaded_dup},
            follow=True,
        )
        self.assertContains(resp2, "Duplicate upload blocked")
        prod.refresh_from_db()
        self.assertEqual(prod.current_stock, initial_stock - 4)

    def test_purchase_order_generation_and_receiving(self):
        prod = Product.objects.get(sku="SKU-101")
        before_stock = prod.current_stock
        resp = self.owner_client.post(
            reverse("replenishment"),
            {"action": "generate_po", "product_ids": [str(prod.id)]},
        )
        self.assertEqual(resp.status_code, 302)
        po = PurchaseOrder.objects.filter(status=PurchaseOrder.STATUS_PENDING).first()
        self.assertIsNotNone(po)

        # Once added to a pending shopping list, SKU-101 should disappear from "To Buy" and move to "On the Way"
        after_po_analytics = compute_store_analytics()
        canton = next(r for r in after_po_analytics["products"] if r["sku"] == "SKU-101")
        self.assertEqual(canton["status"], "On Order")
        self.assertEqual(canton["recommended_qty"], 0)
        buy_page = self.owner_client.get(reverse("replenishment"))
        self.assertNotIn(prod.sku, [r["sku"] for r in buy_page.context["displayed_products"]])
        on_order_page = self.owner_client.get(reverse("replenishment") + "?tab=on_order")
        self.assertIn(prod.sku, [r["sku"] for r in on_order_page.context["displayed_products"]])

        ordered_qty = po.items.get(product=prod).quantity_ordered
        resp = self.owner_client.post(
            reverse("replenishment"),
            {"action": "receive_po", "po_id": po.id},
        )
        self.assertEqual(resp.status_code, 302)
        prod.refresh_from_db()
        self.assertEqual(prod.current_stock, before_stock + ordered_qty)

    def test_shelf_count_calculates_sold_automatically(self):
        prod = Product.objects.get(sku="SKU-118")
        initial_stock = prod.current_stock
        remaining = initial_stock - 5
        resp = self.staff_client.post(
            reverse("sales"),
            {
                "action": "shelf_count",
                "shelf_date": timezone.localdate().isoformat(),
                f"shelf_rem_{prod.id}": str(remaining),
            },
        )
        self.assertEqual(resp.status_code, 302)
        prod.refresh_from_db()
        self.assertEqual(prod.current_stock, remaining)
        self.assertTrue(
            SalesTransaction.objects.filter(
                product=prod, quantity_sold=5, source=SalesTransaction.SOURCE_TALLY
            ).exists()
        )

    def test_language_switch_hiligaynon_and_tagalog(self):
        resp = self.owner_client.post(reverse("set_language"), {"lang": "hil"})
        self.assertEqual(resp.status_code, 302)
        dash = self.owner_client.get(reverse("dashboard"))
        self.assertContains(dash, "Kabilugan sang Tindahan")
        self.assertContains(dash, "3 ka Lakang Subong nga Adlaw")

    def test_all_remaining_buttons_and_forms_work(self):
        # 1. Settings save_store button
        r = self.owner_client.post(
            reverse("settings"),
            {
                "action": "save_store",
                "name": "Aling Nena's Mini-Grocery",
                "location": "Victorias City",
                "owner_name": "Elena M. Dela Cruz",
                "ma_window_days": "7",
                "service_level_z": "1.65",
                "coverage_days": "7",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Store profile and AI defaults saved.")

        # 2. Inventory create, edit, adjust, archive buttons
        r = self.owner_client.post(
            reverse("inventory"),
            {
                "action": "create_product",
                "sku": "BTN-TEST-1",
                "name": "Button Audit Item",
                "category": "Snacks & Biscuits",
                "unit_label": "packs",
                "supplier_name": "Victorias Wholesale",
                "unit_cost": "20.00",
                "selling_price": "28.00",
                "current_stock": "15",
                "lead_time_days": "2",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        p = Product.objects.get(sku="BTN-TEST-1")
        self.assertEqual(p.unit_label, "packs")

        r = self.owner_client.post(
            reverse("inventory"),
            {
                "action": "adjust_stock",
                "product_id": p.id,
                "adj_type": "add",
                "adj_qty": "10",
                "adj_note": "Delivery test",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.current_stock, 25)

        r = self.owner_client.post(
            reverse("inventory"),
            {"action": "delete_product", "product_id": p.id},
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertFalse(p.is_active)

        # 3. Inspect AI JSON & Print PO Slip & Sample/Export CSV buttons
        sample_prod = Product.objects.filter(is_active=True).first()
        self.assertEqual(self.owner_client.get(reverse("inspect_ai_json", args=[sample_prod.id])).status_code, 200)
        self.assertEqual(self.owner_client.get(reverse("download_sample_csv")).status_code, 200)
        self.assertEqual(self.owner_client.get(reverse("export_sales_csv")).status_code, 200)
        po = PurchaseOrder.objects.first()
        self.assertEqual(self.owner_client.get(reverse("po_print", args=[po.id])).status_code, 200)

    def test_supplier_directory_and_grouped_shopping_lists(self):
        # 1. Seeded suppliers are linked and grouped on What to Buy Today
        self.assertEqual(Supplier.objects.filter(is_active=True).count(), 5)
        analytics = compute_store_analytics()
        self.assertGreaterEqual(len(analytics["supplier_order_groups"]), 2)

        # 2. Dedicated My Suppliers tab works for owner and blocks staff
        self.assertEqual(self.owner_client.get(reverse("suppliers")).status_code, 200)
        self.assertEqual(self.staff_client.get(reverse("suppliers")).status_code, 302)

        r = self.owner_client.post(
            reverse("suppliers"),
            {
                "action": "add_supplier",
                "name": "Silay Wholesale Mart",
                "contact_person": "Kuya Ben",
                "contact_number": "0917-111-2222",
                "default_lead_time_days": "3",
                "notes": "Delivers Tue/Fri",
            },
            follow=True,
        )
        self.assertEqual(r.status_code, 200)
        supp = Supplier.objects.get(name="Silay Wholesale Mart")
        self.assertEqual(supp.contact_person, "Kuya Ben")
        # 0917-111-2222 must be normalized into standard PH format +63 917 111 2222
        self.assertEqual(supp.contact_number, "+63 917 111 2222")

        # Invalid non-PH phone number must be rejected
        self.owner_client.post(
            reverse("suppliers"),
            {
                "action": "add_supplier",
                "name": "Bad Phone Supplier",
                "contact_person": "Test",
                "contact_number": "12345",
                "default_lead_time_days": "2",
            },
        )
        self.assertFalse(Supplier.objects.filter(name="Bad Phone Supplier").exists())

        r_edit = self.owner_client.post(
            reverse("suppliers"),
            {
                "action": "edit_supplier",
                "supplier_id": supp.id,
                "name": "Silay Wholesale Mart",
                "contact_person": "Ate Liza",
                "contact_number": "0917-333-4444",
                "default_lead_time_days": "2",
                "notes": "Updated schedule",
            },
            follow=True,
        )
        self.assertEqual(r_edit.status_code, 200)
        supp.refresh_from_db()
        self.assertEqual(supp.contact_person, "Ate Liza")

        r2 = self.owner_client.post(
            reverse("suppliers"),
            {"action": "delete_supplier", "supplier_id": supp.id},
            follow=True,
        )
        self.assertEqual(r2.status_code, 200)
        supp.refresh_from_db()
        self.assertFalse(supp.is_active)

        # 3. Selecting low items from 2 different suppliers splits cleanly into 2 supplier POs
        coke = Product.objects.get(sku="SKU-124")   # Bacolod Beverage Depot
        canton = Product.objects.get(sku="SKU-101") # Victorias Wholesale Trading
        resp = self.owner_client.post(
            reverse("replenishment"),
            {"action": "generate_po", "product_ids": [str(coke.id), str(canton.id)]},
        )
        self.assertEqual(resp.status_code, 302)
        pending_pos = list(PurchaseOrder.objects.filter(status=PurchaseOrder.STATUS_PENDING))
        self.assertEqual(len(pending_pos), 2)
        self.assertEqual(
            {p.supplier_name for p in pending_pos},
            {"Bacolod Beverage Depot", "Victorias Wholesale Trading"},
        )

        # 4. Cancelling a pending PO restores its item back to "To Buy"
        coke_po = next(p for p in pending_pos if p.supplier_name == "Bacolod Beverage Depot")
        self.owner_client.post(
            reverse("replenishment"),
            {"action": "cancel_po", "po_id": coke_po.id},
        )
        coke_po.refresh_from_db()
        self.assertEqual(coke_po.status, PurchaseOrder.STATUS_CANCELLED)
        buy_page = self.owner_client.get(reverse("replenishment"))
        self.assertIn("SKU-124", [r["sku"] for r in buy_page.context["displayed_products"]])

        # 5. Tampered qty_ POST parameter is ignored (exact AI recommended_qty is enforced), plus short delivery & cost update on receive
        coke_before = coke.current_stock
        expected_ai_qty = next(r["recommended_qty"] for r in compute_store_analytics()["products"] if r["sku"] == "SKU-124")
        self.owner_client.post(
            reverse("replenishment"),
            {
                "action": "generate_po",
                "product_ids": [str(coke.id)],
                f"qty_{coke.id}": "999",
            },
        )
        new_coke_po = PurchaseOrder.objects.filter(
            supplier_name="Bacolod Beverage Depot", status=PurchaseOrder.STATUS_PENDING
        ).first()
        self.assertIsNotNone(new_coke_po)
        po_item = new_coke_po.items.get(product=coke)
        self.assertEqual(po_item.quantity_ordered, expected_ai_qty)

        self.owner_client.post(
            reverse("replenishment"),
            {
                "action": "receive_po",
                "po_id": new_coke_po.id,
                f"recv_qty_{po_item.id}": "24",
                f"recv_cost_{po_item.id}": "180.00",
            },
        )
        coke.refresh_from_db()
        po_item.refresh_from_db()
        self.assertEqual(coke.current_stock, coke_before + 24)
        self.assertEqual(float(coke.unit_cost), 180.00)
        self.assertEqual(po_item.quantity_received, 24)

        # 6. My Suppliers reflects completed deliveries, spend & actual delivery average
        supp_page = self.owner_client.get(reverse("suppliers"))
        bev_row = next(r for r in supp_page.context["supplier_rows"] if r["supplier"].name == "Bacolod Beverage Depot")
        self.assertEqual(bev_row["completed_orders"], 1)
        self.assertEqual(bev_row["total_spend"], 24 * 180.0)
        self.assertIsNotNone(bev_row["actual_avg_lead"])

    def test_special_occasions_tracking_and_forecast_integration(self):
        # 1. Seeded occasions include past Barangay Fiesta and upcoming Early Christmas Market Rush
        analytics = compute_store_analytics()
        self.assertGreaterEqual(len(analytics["upcoming_occasions"]), 1)
        chart_occ_names = [o["name"] for o in analytics["chart_occasions"] if o]
        self.assertIn("Barangay Fiesta", chart_occ_names)
        self.assertIn("Early Christmas Market Rush", chart_occ_names)

        # 2. Dashboard and Replenishment show the upcoming occasion banner
        dash = self.owner_client.get(reverse("dashboard"))
        self.assertContains(dash, "Early Christmas Market Rush")

        # 3. Owner can add and delete a custom special occasion in Settings
        target_date = (timezone.localdate() + timedelta(days=5)).isoformat()
        r_add = self.owner_client.post(
            reverse("settings"),
            {
                "action": "add_occasion",
                "name": "Store Anniversary Sale",
                "occasion_date": target_date,
                "impact_level": SpecialOccasion.IMPACT_VERY_BUSY,
                "notes": "Promo discounts all day",
            },
            follow=True,
        )
        self.assertEqual(r_add.status_code, 200)
        occ = SpecialOccasion.objects.get(name="Store Anniversary Sale")
        updated = compute_store_analytics()
        self.assertTrue(any(o["name"] == "Store Anniversary Sale" for o in updated["upcoming_occasions"]))

        r_del = self.owner_client.post(
            reverse("settings"),
            {"action": "delete_occasion", "occasion_id": occ.id},
            follow=True,
        )
        self.assertEqual(r_del.status_code, 200)
        self.assertFalse(SpecialOccasion.objects.filter(pk=occ.id).exists())

    def test_clean_data_validation_and_upgraded_ordering_logic(self):
        # 1. ABC-differentiated service levels & upcoming occasion boost on Group A
        analytics = compute_store_analytics()
        coke = next(r for r in analytics["products"] if r["sku"] == "SKU-124")
        wax = next(r for r in analytics["products"] if r["sku"] == "SKU-319")
        self.assertEqual(coke["service_target_pct"], 95)
        self.assertEqual(wax["service_target_pct"], 80)
        self.assertGreater(coke["occasion_extra_qty"], 0)

        # 2. Placing an order for Coke uses exact AI quantity and moves it cleanly to "On Order"
        coke_obj = Product.objects.get(sku="SKU-124")
        self.owner_client.post(
            reverse("replenishment"),
            {"action": "generate_po", "product_ids": [str(coke_obj.id)]},
        )
        after = compute_store_analytics()
        coke_after = next(r for r in after["products"] if r["sku"] == "SKU-124")
        self.assertEqual(coke_after["status"], "On Order")
        self.assertEqual(coke_after["recommended_qty"], 0)

        # 3. Unified Restock & Alerts tabs (including overstock) work cleanly
        over_page = self.owner_client.get(reverse("replenishment") + "?tab=overstock")
        self.assertEqual(over_page.status_code, 200)
        self.assertGreater(over_page.context["overstock_count"], 0)

        # 4. Clean & realistic data guardrails block future dates, absurd quantities & negative margin
        future_date = (timezone.localdate() + timedelta(days=5)).isoformat()
        before_count = SalesTransaction.objects.count()
        self.owner_client.post(
            reverse("sales"),
            {"action": "manual_sale", "product": coke_obj.id, "sale_date": future_date, "quantity_sold": 2},
        )
        self.owner_client.post(
            reverse("sales"),
            {"action": "manual_sale", "product": coke_obj.id, "sale_date": timezone.localdate().isoformat(), "quantity_sold": 9999},
        )
        self.assertEqual(SalesTransaction.objects.count(), before_count)

        bad_csv = f"date,sku,quantity\n{future_date},SKU-124,2\n{timezone.localdate().isoformat()},SKU-124,9999\n".encode("utf-8")
        uploaded = SimpleUploadedFile("bad_data.csv", bad_csv, content_type="text/csv")
        self.owner_client.post(reverse("sales"), {"action": "csv_import", "csv_file": uploaded})
        self.assertEqual(SalesTransaction.objects.count(), before_count)

        # Negative-margin product rejected
        self.owner_client.post(
            reverse("inventory"),
            {
                "action": "create_product",
                "sku": "BAD-MARGIN",
                "name": "Negative Margin Item",
                "category": "Snacks & Biscuits",
                "unit_label": "packs",
                "supplier_name": "Victorias Wholesale Trading",
                "unit_cost": "100.00",
                "selling_price": "80.00",
                "current_stock": "10",
                "lead_time_days": "2",
            },
        )
        self.assertFalse(Product.objects.filter(sku="BAD-MARGIN").exists())

    def test_restock_revenue_and_profit_projections(self):
        page = self.owner_client.get(reverse("replenishment"))
        self.assertEqual(page.status_code, 200)
        self.assertGreater(page.context["visible_buy_total"], 0)
        self.assertGreater(page.context["visible_buy_revenue"], page.context["visible_buy_total"])
        self.assertGreater(page.context["visible_buy_profit"], 0)

    def test_quick_price_editing_and_validation(self):
        coke = Product.objects.get(sku="SKU-124")

        # 1. Owner can update cost & selling price from My Products & Stocks
        resp = self.owner_client.post(
            reverse("inventory"),
            {
                "action": "update_price",
                "product_id": coke.id,
                "unit_cost": "15.00",
                "selling_price": "20.00",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        coke.refresh_from_db()
        self.assertEqual(float(coke.unit_cost), 15.00)
        self.assertEqual(float(coke.selling_price), 20.00)

        # 2. Owner can update price via AJAX from Record Daily Sales without losing form state
        ajax_resp = self.owner_client.post(
            reverse("update_product_price", args=[coke.id]),
            {"unit_cost": "15.50", "selling_price": "21.00"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(ajax_resp.status_code, 200)
        payload = ajax_resp.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["selling_price"], "21.00")
        coke.refresh_from_db()
        self.assertEqual(float(coke.selling_price), 21.00)

        # 3. Selling price lower than supplier cost is rejected
        bad_resp = self.owner_client.post(
            reverse("update_product_price", args=[coke.id]),
            {"unit_cost": "25.00", "selling_price": "20.00"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(bad_resp.status_code, 400)
        coke.refresh_from_db()
        self.assertEqual(float(coke.selling_price), 21.00)

        # 4. Non-owner staff cannot change product prices
        staff_resp = self.staff_client.post(
            reverse("update_product_price", args=[coke.id]),
            {"unit_cost": "10.00", "selling_price": "12.00"},
        )
        self.assertEqual(staff_resp.status_code, 302)
        coke.refresh_from_db()
        self.assertEqual(float(coke.selling_price), 21.00)

        # 5. Owner can add a product with a custom unit (e.g., trays) and invalid custom units are blocked
        self.owner_client.post(
            reverse("inventory"),
            {
                "action": "create_product",
                "sku": "EGG-301",
                "name": "Fresh Farm Eggs",
                "category": "Staple Grains",
                "unit_label": "  Trays ",
                "supplier_name": "Victorias Wholesale Trading",
                "unit_cost": "195.00",
                "selling_price": "225.00",
                "current_stock": "8",
                "lead_time_days": "2",
            },
        )
        eggs = Product.objects.get(sku="EGG-301")
        self.assertEqual(eggs.unit_label, "trays")

        self.owner_client.post(
            reverse("inventory"),
            {
                "action": "create_product",
                "sku": "BAD-UNIT",
                "name": "Bad Unit Item",
                "category": "Snacks & Biscuits",
                "unit_label": "__custom__",
                "supplier_name": "Victorias Wholesale Trading",
                "unit_cost": "10.00",
                "selling_price": "15.00",
                "current_stock": "5",
                "lead_time_days": "2",
            },
        )
        self.assertFalse(Product.objects.filter(sku="BAD-UNIT").exists())

    def test_delivery_discrepancy_report_and_resolution(self):
        coke = Product.objects.get(sku="SKU-124")
        coke_before = coke.current_stock

        # 1. Place order for Coke
        self.owner_client.post(
            reverse("replenishment"),
            {"action": "generate_po", "product_ids": [str(coke.id)]},
        )
        po = PurchaseOrder.objects.filter(
            supplier_name="Bacolod Beverage Depot", status=PurchaseOrder.STATUS_PENDING
        ).first()
        self.assertIsNotNone(po)
        po_item = po.items.get(product=coke)
        ordered = po_item.quantity_ordered
        short_received = max(1, ordered - 30)
        missing = ordered - short_received

        # 2. Confirm short delivery with discrepancy reason & notes
        self.owner_client.post(
            reverse("replenishment"),
            {
                "action": "receive_po",
                "po_id": po.id,
                f"recv_qty_{po_item.id}": str(short_received),
                f"recv_cost_{po_item.id}": f"{coke.unit_cost:.2f}",
                "discrepancy_reason": DeliveryDiscrepancyReport.REASON_SHORT,
                "discrepancy_notes": "Driver promised missing bottles on Friday",
            },
        )
        coke.refresh_from_db()
        self.assertEqual(coke.current_stock, coke_before + short_received)

        # 3. Formal discrepancy report was issued automatically
        report = DeliveryDiscrepancyReport.objects.get(purchase_order=po)
        self.assertTrue(report.report_number.startswith(f"DR-{timezone.localdate().year}-"))
        self.assertEqual(report.status, DeliveryDiscrepancyReport.STATUS_OPEN)
        self.assertEqual(report.variance_qty, -missing)
        self.assertEqual(report.reason, DeliveryDiscrepancyReport.REASON_SHORT)
        self.assertIn("Friday", report.notes)

        # 4. Printable report page loads cleanly and My Suppliers shows 1 open report
        rep_page = self.owner_client.get(reverse("discrepancy_report", args=[po.id]))
        self.assertEqual(rep_page.status_code, 200)
        self.assertContains(rep_page, report.report_number)
        self.assertContains(rep_page, "Friday")

        supp_page = self.owner_client.get(reverse("suppliers"))
        bev_row = next(r for r in supp_page.context["supplier_rows"] if r["supplier"].name == "Bacolod Beverage Depot")
        self.assertEqual(bev_row["open_discrepancies"], 1)

        # 5. Resolve discrepancy as balance_delivered -> adds missing units to stock & closes report
        self.owner_client.post(
            reverse("replenishment"),
            {
                "action": "resolve_discrepancy",
                "report_id": report.id,
                "resolution_type": "balance_delivered",
                "resolution_note": "Remaining bottles arrived on Friday morning",
            },
        )
        report.refresh_from_db()
        coke.refresh_from_db()
        self.assertEqual(report.status, DeliveryDiscrepancyReport.STATUS_RESOLVED)
        self.assertEqual(coke.current_stock, coke_before + ordered)

        supp_after = self.owner_client.get(reverse("suppliers"))
        bev_after = next(r for r in supp_after.context["supplier_rows"] if r["supplier"].name == "Bacolod Beverage Depot")
        self.assertEqual(bev_after["open_discrepancies"], 0)
        self.assertEqual(bev_after["total_discrepancies"], 1)

    def test_custom_coverage_days_setting(self):
        from dss.models import StoreProfile

        # 1. Custom 5 days saved via Restock Rules
        self.owner_client.post(
            reverse("replenishment"),
            {"action": "update_ai_config", "ma_window_days": "7", "service_level_z": "1.65", "coverage_days": "5"},
        )
        self.assertEqual(StoreProfile.get_solo().coverage_days, 5)

        # 2. Custom 21 days saved via Store Settings
        store = StoreProfile.get_solo()
        self.owner_client.post(
            reverse("settings"),
            {
                "action": "save_store",
                "name": store.name,
                "location": store.location,
                "owner_name": store.owner_name,
                "ma_window_days": "7",
                "service_level_z": "1.65",
                "coverage_days": "21",
            },
        )
        self.assertEqual(StoreProfile.get_solo().coverage_days, 21)

        # 3. Out-of-range (e.g., 90 days) is blocked
        self.owner_client.post(
            reverse("replenishment"),
            {"action": "update_ai_config", "ma_window_days": "7", "service_level_z": "1.65", "coverage_days": "90"},
        )
        self.assertEqual(StoreProfile.get_solo().coverage_days, 21)
