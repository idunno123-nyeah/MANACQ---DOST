import random
from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from dss.models import (
    DeliveryDiscrepancyReport,
    IsoEvaluation,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesTransaction,
    SpecialOccasion,
    StaffProfile,
    StockMovement,
    StoreProfile,
    Supplier,
)


class Command(BaseCommand):
    help = "Seeds the single-store RetailAI DSS database with authorized accounts, 14 realistic PH retail SKUs, and 90 days of historical sales."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Clear existing products, sales, stock movements, and POs before seeding.",
        )

    def handle(self, *args, **options):
        rng = random.Random(2026)  # Deterministic seeded dataset for repeatable Phase 3 testing

        if options["reset"]:
            DeliveryDiscrepancyReport.objects.all().delete()
            SalesTransaction.objects.all().delete()
            StockMovement.objects.all().delete()
            PurchaseOrderItem.objects.all().delete()
            PurchaseOrder.objects.all().delete()
            Product.objects.all().delete()
            Supplier.objects.all().delete()
            SpecialOccasion.objects.all().delete()

        # 1. Store Profile (Single Store)
        store = StoreProfile.get_solo()
        store.name = "Aling Nena's Mini-Grocery"
        store.location = "Victorias City Public Market, 3rd District, Negros Occidental"
        store.owner_name = "Elena M. Dela Cruz"
        store.ma_window_days = 7
        store.service_level_z = Decimal("1.65")
        store.coverage_days = 7
        store.save()

        # 2. Authorized Business Personnel Accounts
        owner_user, created = User.objects.get_or_create(
            username="owner",
            defaults={
                "first_name": "Elena",
                "last_name": "Dela Cruz",
                "email": "owner@alingnenastore.ph",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        owner_user.set_password("owner1234")
        owner_user.save()
        StaffProfile.objects.update_or_create(
            user=owner_user, defaults={"role": StaffProfile.ROLE_OWNER}
        )

        staff_user, _ = User.objects.get_or_create(
            username="staff",
            defaults={
                "first_name": "Mark",
                "last_name": "Villanueva",
                "email": "staff@alingnenastore.ph",
            },
        )
        staff_user.set_password("staff1234")
        staff_user.save()
        StaffProfile.objects.update_or_create(
            user=staff_user, defaults={"role": StaffProfile.ROLE_STAFF}
        )

        # 2b. Seed Local Suppliers (Owner-Only Directory — Standard PH Mobile Format)
        supplier_defs = [
            ("Victorias Wholesale Trading", "Kuya Jun", "+63 917 512 3401", 2, "Victorias Public Market — noodles, canned goods & snacks"),
            ("Negros FMCG Distributors", "Ate Marites", "+63 928 641 8820", 2, "Route delivery Tue/Thu/Sat — coffee, milk & sardines"),
            ("Victorias Rice Millers Coop", "Mang Boy", "+63 919 833 4510", 2, "Direct mill delivery — 5kg & 25kg local rice sacks"),
            ("Bacolod Beverage Depot", "Sir Paolo", "+63 917 704 9912", 2, "Softdrinks & beverage cases — text before 2 PM"),
            ("Island Home Supplies", "Ma'am Grace", "+63 998 310 6744", 4, "Household & laundry supplies — order early"),
        ]
        supplier_map = {}
        for s_name, s_person, s_num, s_lead, s_notes in supplier_defs:
            s_obj, _ = Supplier.objects.update_or_create(
                name=s_name,
                defaults={
                    "contact_person": s_person,
                    "contact_number": s_num,
                    "default_lead_time_days": s_lead,
                    "notes": s_notes,
                    "is_active": True,
                },
            )
            supplier_map[s_name] = s_obj

        # 3. 25 Official DTI 2026 SRP Store Items (Basic Necessities & Prime Commodities — Visayas & Mindanao / WMKT SRPs)
        # Source: DTI SRP Bulletin effective 02 February until 10 May 2026
        # Tuple: (sku, name, cat, unit_label, supplier, cost, price, stock, lead_time, base_daily, trend_slope, history_days)
        catalog = [
            # Group A — Fast-Moving DTI Basic Necessities
            ("SKU-104", "Bear Brand Powdered Milk 135g", "Dairy & Beverage", "packs", "Negros FMCG Distributors", "41.50", "50.00", 8, 2, 7.5, 0.014, 90),
            ("SKU-124", "Wilkins Distilled Water 1L", "Dairy & Beverage", "bottles", "Bacolod Beverage Depot", "20.00", "25.00", 11, 2, 12.0, 0.020, 90),
            ("SKU-118", "Pinoy Tasty 450g", "Staple Grains", "packs", "Victorias Rice Millers Coop", "36.50", "44.00", 40, 2, 6.5, 0.008, 90),
            ("SKU-208", "Argentina Corned Beef 175g", "Canned Goods", "cans", "Victorias Wholesale Trading", "34.50", "41.75", 9, 3, 5.2, 0.008, 90),
            ("SKU-135", "Angel Filled Evaporated Milk 370ml", "Dairy & Beverage", "cans", "Negros FMCG Distributors", "40.00", "48.00", 8, 2, 4.8, 0.008, 90),
            ("SKU-140", "Jersey Sweetened Condensed Creamer 390g", "Dairy & Beverage", "cans", "Negros FMCG Distributors", "37.00", "44.50", 28, 2, 4.4, 0.006, 90),
            ("SKU-145", "Alaska Fortified Powdered Milk 165g", "Dairy & Beverage", "packs", "Negros FMCG Distributors", "36.50", "44.00", 26, 2, 4.2, 0.006, 90),
            ("SKU-101", "Lucky Me! Instant Mami Chicken 55g", "Instant Noodles", "packs", "Victorias Wholesale Trading", "7.00", "8.75", 14, 2, 18.0, 0.030, 90),
            ("SKU-112", "Great Taste Original Twin Pack 33g", "Coffee & Beverage", "sachets", "Negros FMCG Distributors", "8.00", "10.00", 12, 2, 15.0, 0.022, 90),
            # Group B — Steady Everyday DTI Essentials
            ("SKU-130", "Nescafe Original 3-in-1 20g", "Coffee & Beverage", "sachets", "Negros FMCG Distributors", "6.25", "7.75", 64, 2, 13.5, 0.010, 90),
            ("SKU-150", "Kopiko Black 3-in-1 30g", "Coffee & Beverage", "sachets", "Negros FMCG Distributors", "6.80", "8.50", 54, 2, 11.5, 0.008, 90),
            ("SKU-224", "555 Bonus Pack Sardines 155g", "Canned Goods", "cans", "Negros FMCG Distributors", "16.00", "19.65", 34, 3, 5.2, 0.004, 90),
            ("SKU-231", "Pinoy Pandesal (10pcs/pack) 250g", "Snacks & Biscuits", "packs", "Victorias Wholesale Trading", "22.50", "27.25", 26, 2, 4.0, 0.004, 90),
            ("SKU-260", "Nature's Spring Purified Water 500ml", "Dairy & Beverage", "bottles", "Bacolod Beverage Depot", "8.25", "10.50", 14, 2, 9.5, 0.012, 90),
            ("SKU-265", "Argentina Meat Loaf 170g", "Canned Goods", "cans", "Victorias Wholesale Trading", "20.50", "25.25", 28, 3, 3.6, 0.004, 90),
            ("SKU-270", "Safeguard Pure White Soap 55g", "Personal Care", "bars", "Island Home Supplies", "18.00", "22.00", 26, 3, 3.4, 0.003, 90),
            ("SKU-242", "Surf ActivClean Kalamansi Bar 360g", "Household Care", "bars", "Island Home Supplies", "18.50", "23.00", 10, 3, 4.2, -0.008, 90),
            # Group C — Condiments, Salt, New Item & Slow-Moving DTI Prime Commodities
            ("SKU-215", "Silver Swan Soy Sauce 350ml", "Condiments", "bottles", "Victorias Wholesale Trading", "16.75", "20.75", 26, 3, 2.8, 0.000, 90),
            ("SKU-275", "Datu Puti White Vinegar 350ml", "Condiments", "bottles", "Victorias Wholesale Trading", "15.00", "18.75", 24, 3, 2.6, 0.000, 90),
            ("SKU-280", "Palmolive Naturals Soap 55g", "Personal Care", "bars", "Island Home Supplies", "13.75", "17.00", 28, 3, 2.8, 0.002, 90),
            ("SKU-285", "Fidel Refined Iodized Salt 250g (Vis/Min)", "Condiments", "packs", "Victorias Wholesale Trading", "9.75", "12.25", 34, 3, 3.2, 0.000, 90),
            ("SKU-250", "Purefoods Chinese Style Luncheon Meat 165g", "Canned Goods", "cans", "Victorias Wholesale Trading", "33.00", "40.00", 16, 2, 2.6, 0.006, 5),
            ("SKU-319", "Energizer Max AA (Blister Pack of 4)", "Household Care", "packs", "Island Home Supplies", "168.00", "206.25", 10, 5, 0.25, -0.001, 90),
            ("SKU-335", "Eveready Heavy Duty Red AA (Pack of 2)", "Household Care", "packs", "Island Home Supplies", "21.50", "27.00", 24, 4, 0.40, 0.000, 90),
            ("SKU-326", "Liwanag Esperma Candle #05 (20pcs/pack)", "Household Care", "packs", "Island Home Supplies", "72.00", "88.05", 14, 4, 0.35, 0.000, 90),
        ]

        today = timezone.localdate()
        sales_to_create = []

        for sku, name, cat, unit_label, supp, cost, price, stock, lead, base_daily, slope, h_days in catalog:
            prod, was_created = Product.objects.update_or_create(
                sku=sku,
                defaults={
                    "name": name,
                    "category": cat,
                    "unit_label": unit_label,
                    "supplier": supplier_map.get(supp),
                    "supplier_name": supp,
                    "unit_cost": Decimal(cost),
                    "selling_price": Decimal(price),
                    "current_stock": stock,
                    "lead_time_days": lead,
                },
            )

            # Generate realistic daily retail sales history with weekdays, weekends, paydays & fiesta spikes
            if not prod.sales.exists():
                for day_idx in range(h_days):
                    sale_date = today - timedelta(days=(h_days - 1) - day_idx)
                    # Realistic PH retail rhythm: slower Tue/Wed, busy Sat/Sun, payday 15th/30th surge
                    if sale_date.weekday() in (5, 6):
                        dow_mult = 1.24
                    elif sale_date.weekday() in (1, 2):
                        dow_mult = 0.88
                    else:
                        dow_mult = 1.00
                    payday_mult = 1.25 if sale_date.day in (15, 16, 30, 31, 1) else 1.0
                    expected = max(0.0, (base_daily + slope * day_idx) * dow_mult * payday_mult)

                    if expected < 1.0:
                        qty = 1 if rng.random() < expected else 0
                    else:
                        noise = rng.gauss(0, expected * 0.14)
                        qty = max(0, int(round(expected + noise)))

                    # Inject one realistic barangay fiesta / bulk order spike 4 days ago on Instant Mami
                    if sku == "SKU-101" and sale_date == today - timedelta(days=4):
                        qty = 60

                    if qty > 0:
                        unit_c = Decimal(cost)
                        unit_p = Decimal(price)
                        sales_to_create.append(
                            SalesTransaction(
                                product=prod,
                                sale_date=sale_date,
                                quantity_sold=qty,
                                unit_cost=unit_c,
                                unit_price=unit_p,
                                total_amount=Decimal(qty) * unit_p,
                                source=SalesTransaction.SOURCE_SEEDED,
                                recorded_by=owner_user,
                            )
                        )

        if sales_to_create:
            SalesTransaction.objects.bulk_create(sales_to_create)

        # 4. Seed one historical Received Purchase Order & one ISO/IEC 25010 response
        if not PurchaseOrder.objects.exists():
            bread = Product.objects.get(sku="SKU-118")
            po_cost = Decimal("50") * bread.unit_cost
            po = PurchaseOrder.objects.create(
                po_number="PO-2026-0001",
                supplier=bread.supplier,
                supplier_name=bread.supplier_name,
                order_date=today - timedelta(days=3),
                status=PurchaseOrder.STATUS_RECEIVED,
                total_estimated_cost=po_cost,
                created_by=owner_user,
                received_at=timezone.now() - timedelta(days=2),
            )
            PurchaseOrderItem.objects.create(
                purchase_order=po,
                product=bread,
                quantity_ordered=50,
                quantity_received=50,
                unit_cost=bread.unit_cost,
                subtotal=po_cost,
            )
            StockMovement.objects.create(
                product=bread,
                movement_type=StockMovement.TYPE_RESTOCK_PO,
                quantity_delta=50,
                balance_after=bread.current_stock,
                reference_note="Initial Seeded PO-2026-0001 Received (50 packs)",
                created_by=owner_user,
            )

        if not SpecialOccasion.objects.exists():
            yr = today.year
            occasion_defs = [
                # Matches the exact fiesta bulk-order spike injected 4 days ago on SKU-101
                ("Barangay Fiesta", today - timedelta(days=4), SpecialOccasion.IMPACT_VERY_BUSY, False, "Local barangay fiesta & bulk neighborhood orders"),
                # Upcoming special event inside the next 7 days so the owner sees live forecast lift + heads-up banner
                ("Early Christmas Market Rush", today + timedelta(days=3), SpecialOccasion.IMPACT_BUSY, False, "Weekend holiday grocery shopping rush"),
                # Recurring Philippine & Victorias City holidays
                ("New Year's Day", date(yr, 1, 1), SpecialOccasion.IMPACT_BUSY, True, "Holiday family gatherings"),
                ("Kadalag-an Festival (Victorias City)", date(yr, 3, 21), SpecialOccasion.IMPACT_VERY_BUSY, True, "Annual Victorias City charter festival"),
                ("All Saints' Day (Undas)", date(yr, 11, 1), SpecialOccasion.IMPACT_BUSY, True, "Candles, drinks, and snacks demand spike"),
                ("Bonifacio Day", date(yr, 11, 30), SpecialOccasion.IMPACT_BUSY, True, "National holiday + month-end payday"),
                ("Christmas Eve", date(yr, 12, 24), SpecialOccasion.IMPACT_VERY_BUSY, True, "Peak Noche Buena grocery buying"),
                ("Christmas Day", date(yr, 12, 25), SpecialOccasion.IMPACT_VERY_BUSY, True, "Holiday drinks & pantry restock"),
                ("Rizal Day", date(yr, 12, 30), SpecialOccasion.IMPACT_BUSY, True, "Holiday + year-end prep"),
                ("New Year's Eve", date(yr, 12, 31), SpecialOccasion.IMPACT_VERY_BUSY, True, "Peak Media Noche grocery buying"),
            ]
            for o_name, o_date, o_imp, o_rec, o_notes in occasion_defs:
                SpecialOccasion.objects.create(
                    name=o_name,
                    occasion_date=o_date,
                    impact_level=o_imp,
                    is_recurring=o_rec,
                    notes=o_notes,
                )

        if not IsoEvaluation.objects.exists():
            IsoEvaluation.objects.create(
                submitted_by=owner_user,
                respondent_name="Elena M. Dela Cruz (Store Owner)",
                functional_suitability=5,
                usability=5,
                reliability=5,
                performance_efficiency=5,
                comments="Clear low-stock alerts and plain-language restock recommendations save time before going to Victorias Public Market.",
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Product.objects.count()} SKUs and {SalesTransaction.objects.count()} 90-day sales records for {store.name}."
            )
        )
        self.stdout.write("Demo Owner login: username='owner' / password='owner1234'")
        self.stdout.write("Demo Staff login: username='staff' / password='staff1234'")
