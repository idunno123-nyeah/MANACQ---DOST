from decimal import Decimal
from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class StoreProfile(models.Model):
    """Single-store configuration and interpretable AI parameters."""

    name = models.CharField(max_length=150, default="Aling Nena's Mini-Grocery")
    location = models.CharField(
        max_length=255,
        default="Victorias City Public Market, 3rd District, Negros Occidental",
    )
    owner_name = models.CharField(max_length=150, default="Elena M. Dela Cruz")
    ma_window_days = models.PositiveSmallIntegerField(default=7)
    service_level_z = models.DecimalField(
        max_digits=4, decimal_places=2, default=Decimal("1.65")
    )
    coverage_days = models.PositiveSmallIntegerField(default=7)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Store Profile"
        verbose_name_plural = "Store Profile"

    def __str__(self):
        return self.name

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class StaffProfile(models.Model):
    """Extends Django User with RBAC role for authorized business personnel."""

    ROLE_OWNER = "OWNER"
    ROLE_STAFF = "STAFF"
    ROLE_CHOICES = [
        (ROLE_OWNER, "Business Owner / Manager"),
        (ROLE_STAFF, "Authorized Store Staff"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="staff_profile")
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_STAFF)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    @property
    def is_owner(self):
        return self.role == self.ROLE_OWNER or self.user.is_superuser


class Supplier(models.Model):
    """Owner-maintained local wholesaler/supplier directory (no supplier login needed)."""

    name = models.CharField(max_length=150, unique=True)
    contact_person = models.CharField(max_length=100, blank=True)
    contact_number = models.CharField(max_length=60, blank=True)
    default_lead_time_days = models.PositiveSmallIntegerField(default=2)
    notes = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(models.Model):
    """SKU catalog and current inventory balance."""

    CATEGORY_CHOICES = [
        ("Instant Noodles", "Instant Noodles"),
        ("Dairy & Beverage", "Dairy & Beverage"),
        ("Coffee & Beverage", "Coffee & Beverage"),
        ("Staple Grains", "Staple Grains"),
        ("Canned Goods", "Canned Goods"),
        ("Condiments", "Condiments"),
        ("Snacks & Biscuits", "Snacks & Biscuits"),
        ("Household Care", "Household Care"),
        ("Personal Care", "Personal Care"),
    ]

    sku = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=180)
    category = models.CharField(max_length=64, choices=CATEGORY_CHOICES, default="Canned Goods")
    unit_label = models.CharField(
        max_length=24,
        default="pcs",
        help_text="Everyday store unit such as packs, cans, sacks, pouches, bundles, boxes, cases, or pcs.",
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
    )
    supplier_name = models.CharField(max_length=150, default="Victorias Wholesale Trading")
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    current_stock = models.PositiveIntegerField(default=0)
    lead_time_days = models.PositiveSmallIntegerField(default=2)
    min_fallback_stock = models.PositiveIntegerField(
        default=10, help_text="Fallback threshold used for brand-new SKUs with < 7 days sales history."
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sku"]

    def __str__(self):
        return f"{self.sku} — {self.name}"

    def save(self, *args, **kwargs):
        if self.supplier_id and self.supplier:
            self.supplier_name = self.supplier.name
        elif self.supplier_name:
            matched = Supplier.objects.filter(name__iexact=self.supplier_name.strip()).first()
            if matched:
                self.supplier = matched
                self.supplier_name = matched.name
        super().save(*args, **kwargs)

    @property
    def margin_per_unit(self):
        return self.selling_price - self.unit_cost


class CsvImportBatch(models.Model):
    """Audit record for uploaded historical sales CSV files (prevents duplicate imports)."""

    filename = models.CharField(max_length=255)
    file_hash = models.CharField(max_length=64, blank=True, db_index=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    rows_imported = models.PositiveIntegerField(default=0)
    rows_skipped = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.filename} ({self.rows_imported} rows)"


class SalesTransaction(models.Model):
    """Historical and daily sales records (Manual Entry, Daily Tally, or CSV Import)."""

    SOURCE_MANUAL = "MANUAL"
    SOURCE_TALLY = "TALLY"
    SOURCE_CSV = "CSV"
    SOURCE_SEEDED = "SEEDED"
    SOURCE_CHOICES = [
        (SOURCE_MANUAL, "Manual Entry"),
        (SOURCE_TALLY, "Daily Tally"),
        (SOURCE_CSV, "CSV Import"),
        (SOURCE_SEEDED, "Seeded Dataset"),
    ]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="sales")
    sale_date = models.DateField(default=timezone.localdate, db_index=True)
    quantity_sold = models.PositiveIntegerField()
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    source = models.CharField(max_length=16, choices=SOURCE_CHOICES, default=SOURCE_MANUAL)
    csv_batch = models.ForeignKey(
        CsvImportBatch, on_delete=models.SET_NULL, null=True, blank=True, related_name="transactions"
    )
    recorded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    is_voided = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sale_date", "-id"]

    def save(self, *args, **kwargs):
        if self.unit_price is None:
            self.unit_price = self.product.selling_price
        if not self.unit_cost or self.unit_cost == Decimal("0.00"):
            self.unit_cost = self.product.unit_cost
        self.total_amount = Decimal(self.quantity_sold) * self.unit_price
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sale_date} | {self.product.sku} x{self.quantity_sold}"


class StockMovement(models.Model):
    """Immutable inventory ledger tracking every stock-in, sale, adjustment, and PO receipt."""

    TYPE_SALE = "SALE"
    TYPE_RESTOCK_PO = "RESTOCK_PO"
    TYPE_ADJUST_IN = "ADJUST_IN"
    TYPE_ADJUST_OUT = "ADJUST_OUT"
    TYPE_VOID_RETURN = "VOID_RETURN"
    TYPE_CHOICES = [
        (TYPE_SALE, "Sales Deduction"),
        (TYPE_RESTOCK_PO, "PO Stock-In"),
        (TYPE_ADJUST_IN, "Manual Stock-In"),
        (TYPE_ADJUST_OUT, "Spoilage / Deduction"),
        (TYPE_VOID_RETURN, "Void Sale Return"),
    ]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="movements")
    movement_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    quantity_delta = models.IntegerField()
    balance_after = models.PositiveIntegerField()
    reference_note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class PurchaseOrder(models.Model):
    """Supplier restock orders generated from AI replenishment recommendations."""

    STATUS_PENDING = "PENDING"
    STATUS_RECEIVED = "RECEIVED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending Delivery"),
        (STATUS_RECEIVED, "Received"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    po_number = models.CharField(max_length=32, unique=True)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_orders",
    )
    supplier_name = models.CharField(max_length=150, blank=True, default="")
    order_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    total_estimated_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.po_number} ({self.get_status_display()})"


class PurchaseOrderItem(models.Model):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity_ordered = models.PositiveIntegerField()
    quantity_received = models.PositiveIntegerField(null=True, blank=True)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    def save(self, *args, **kwargs):
        effective_qty = self.quantity_received if self.quantity_received is not None else self.quantity_ordered
        self.subtotal = Decimal(effective_qty) * self.unit_cost
        super().save(*args, **kwargs)


class DeliveryDiscrepancyReport(models.Model):
    """Formal receiving report automatically issued when delivered stock differs from ordered stock."""

    REASON_SHORT = "SHORT_DELIVERY"
    REASON_DAMAGED = "DAMAGED"
    REASON_WRONG = "WRONG_ITEM"
    REASON_OVER = "OVER_DELIVERY"
    REASON_OTHER = "OTHER"
    REASON_CHOICES = [
        (REASON_SHORT, "Short-Delivered (Supplier Out of Stock)"),
        (REASON_DAMAGED, "Damaged / Expired on Arrival"),
        (REASON_WRONG, "Wrong Item / Variant Sent"),
        (REASON_OVER, "Over-Delivered (Extra Sent)"),
        (REASON_OTHER, "Other Discrepancy"),
    ]

    STATUS_OPEN = "OPEN"
    STATUS_RESOLVED = "RESOLVED"
    STATUS_CHOICES = [
        (STATUS_OPEN, "Open — Follow Up"),
        (STATUS_RESOLVED, "Resolved"),
    ]

    report_number = models.CharField(max_length=32, unique=True)
    purchase_order = models.OneToOneField(
        PurchaseOrder,
        on_delete=models.CASCADE,
        related_name="discrepancy_report",
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="discrepancy_reports",
    )
    reason = models.CharField(max_length=24, choices=REASON_CHOICES, default=REASON_SHORT)
    notes = models.CharField(max_length=300, blank=True)
    variance_qty = models.IntegerField(default=0, help_text="Total received minus ordered (negative = short, positive = excess).")
    variance_value = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_OPEN)
    resolution_note = models.CharField(max_length=250, blank=True)
    reported_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reported_discrepancies",
    )
    reported_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-reported_at", "-id"]

    def __str__(self):
        return f"{self.report_number} — {self.purchase_order.po_number} ({self.get_status_display()})"


class SpecialOccasion(models.Model):
    """Store-tracked holidays, local fiestas, and special events affecting demand."""

    IMPACT_BUSY = "BUSY"
    IMPACT_VERY_BUSY = "VERY_BUSY"
    IMPACT_QUIET = "QUIET"
    IMPACT_NOTE = "NOTE"
    IMPACT_CHOICES = [
        (IMPACT_BUSY, "Busy (+20% expected sales)"),
        (IMPACT_VERY_BUSY, "Very Busy (+35% expected sales)"),
        (IMPACT_QUIET, "Quiet / Half-Day (−30% sales)"),
        (IMPACT_NOTE, "Note Only (Normal sales)"),
    ]

    MULTIPLIER_MAP = {
        IMPACT_BUSY: 1.20,
        IMPACT_VERY_BUSY: 1.35,
        IMPACT_QUIET: 0.70,
        IMPACT_NOTE: 1.00,
    }
    PCT_LABEL_MAP = {
        IMPACT_BUSY: "+20%",
        IMPACT_VERY_BUSY: "+35%",
        IMPACT_QUIET: "−30%",
        IMPACT_NOTE: "normal",
    }

    name = models.CharField(max_length=120)
    occasion_date = models.DateField(db_index=True)
    impact_level = models.CharField(max_length=16, choices=IMPACT_CHOICES, default=IMPACT_BUSY)
    is_recurring = models.BooleanField(
        default=False,
        help_text="Repeats every year on the same month and day (e.g., Christmas, Undas, annual fiesta).",
    )
    notes = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["occasion_date", "name"]

    def __str__(self):
        return f"{self.name} ({self.occasion_date})"

    @property
    def multiplier(self):
        return self.MULTIPLIER_MAP.get(self.impact_level, 1.0)

    @property
    def impact_pct_label(self):
        return self.PCT_LABEL_MAP.get(self.impact_level, "normal")


class IsoEvaluation(models.Model):
    """ISO/IEC 25010 usability and quality assessment submitted during pilot evaluation."""

    submitted_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    respondent_name = models.CharField(max_length=120, default="Store Owner")
    functional_suitability = models.PositiveSmallIntegerField(default=5)
    usability = models.PositiveSmallIntegerField(default=5)
    reliability = models.PositiveSmallIntegerField(default=5)
    performance_efficiency = models.PositiveSmallIntegerField(default=5)
    comments = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at"]

    @property
    def mean_score(self):
        return round(
            (self.functional_suitability + self.usability + self.reliability + self.performance_efficiency) / 4.0,
            2,
        )
