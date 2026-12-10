import re
from datetime import timedelta
from decimal import Decimal
from django import forms
from django.utils import timezone
from .models import IsoEvaluation, Product, SalesTransaction, SpecialOccasion, StoreProfile, Supplier

MAX_REALISTIC_DAILY_SALE_QTY = 500
MAX_REALISTIC_STOCK = 10000


def normalize_ph_mobile(raw_value):
    """
    Validates and normalizes Philippine mobile numbers into standard `+63 9XX XXX XXXX` format.
    Accepts `09XXXXXXXXX`, `09XX-XXX-XXXX`, `639XXXXXXXXX`, or `+63 9XX XXX XXXX`.
    """
    text = (raw_value or "").strip()
    if not text:
        return ""
    digits = re.sub(r"[\s\-\(\)]+", "", text)
    if digits.startswith("+"):
        digits = digits[1:]
    if re.fullmatch(r"09\d{9}", digits):
        core = digits[1:]  # 9XXXXXXXXX (10 digits)
    elif re.fullmatch(r"639\d{9}", digits):
        core = digits[2:]  # 9XXXXXXXXX (10 digits)
    else:
        raise forms.ValidationError(
            "Enter a valid Philippine mobile number (e.g., 0917 123 4567 or +63 917 123 4567)."
        )
    return f"+63 {core[:3]} {core[3:6]} {core[6:]}"


class SpecialOccasionForm(forms.ModelForm):
    class Meta:
        model = SpecialOccasion
        fields = ["name", "occasion_date", "impact_level", "is_recurring", "notes"]
        widgets = {
            "occasion_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if len(name) < 2:
            raise forms.ValidationError("Please enter a clear occasion name.")
        return name

    def clean_notes(self):
        return (self.cleaned_data.get("notes") or "").strip()


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ["name", "contact_person", "contact_number", "default_lead_time_days", "notes"]

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if len(name) < 2:
            raise forms.ValidationError("Please enter a valid supplier name.")
        return name

    def clean_contact_number(self):
        return normalize_ph_mobile(self.cleaned_data.get("contact_number"))

    def clean_default_lead_time_days(self):
        days = self.cleaned_data.get("default_lead_time_days") or 2
        if days < 1 or days > 30:
            raise forms.ValidationError("Delivery wait must be between 1 and 30 days.")
        return days


class ProductForm(forms.ModelForm):
    supplier_name = forms.CharField(max_length=150, required=False)

    class Meta:
        model = Product
        fields = [
            "sku",
            "name",
            "category",
            "unit_label",
            "supplier",
            "supplier_name",
            "unit_cost",
            "selling_price",
            "current_stock",
            "lead_time_days",
        ]

    def clean_sku(self):
        sku = (self.cleaned_data.get("sku") or "").strip().upper()
        if not sku:
            raise forms.ValidationError("Item code is required.")
        return sku

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if len(name) < 2:
            raise forms.ValidationError("Product name is too short.")
        return name

    def clean_unit_label(self):
        raw = re.sub(r"\s+", " ", (self.cleaned_data.get("unit_label") or "")).strip().lower()
        if not raw or raw == "__custom__":
            raise forms.ValidationError("Please enter a valid unit name (e.g., trays, bars, jars, liters).")
        if len(raw) > 24:
            raise forms.ValidationError("Unit name must be 24 characters or fewer.")
        if not re.fullmatch(r"[a-z0-9][a-z0-9\s\-/\.]{0,23}", raw):
            raise forms.ValidationError("Unit name can only use letters, numbers, spaces, hyphens, or slashes.")
        return raw

    def clean_lead_time_days(self):
        days = self.cleaned_data.get("lead_time_days") or 2
        if days < 1 or days > 30:
            raise forms.ValidationError("Delivery wait must be between 1 and 30 days.")
        return days

    def clean_current_stock(self):
        stock = self.cleaned_data.get("current_stock")
        if stock is None or stock < 0 or stock > MAX_REALISTIC_STOCK:
            raise forms.ValidationError(f"Stock on hand must be between 0 and {MAX_REALISTIC_STOCK:,}.")
        return stock

    def clean(self):
        cleaned = super().clean()
        supplier = cleaned.get("supplier")
        supplier_name = (cleaned.get("supplier_name") or "").strip()
        if supplier:
            cleaned["supplier_name"] = supplier.name
        elif not supplier_name:
            cleaned["supplier_name"] = "Victorias Wholesale Trading"

        cost = cleaned.get("unit_cost")
        price = cleaned.get("selling_price")
        if cost is not None and (cost <= Decimal("0") or cost > Decimal("50000")):
            self.add_error("unit_cost", "Supplier cost must be between ₱0.01 and ₱50,000.")
        if price is not None and (price <= Decimal("0") or price > Decimal("100000")):
            self.add_error("selling_price", "Selling price must be between ₱0.01 and ₱100,000.")
        if cost is not None and price is not None and price < cost:
            self.add_error(
                "selling_price",
                f"Selling price (₱{price}) cannot be lower than supplier cost (₱{cost}).",
            )
        return cleaned


class ManualSaleForm(forms.ModelForm):
    class Meta:
        model = SalesTransaction
        fields = ["product", "sale_date", "quantity_sold"]
        widgets = {
            "sale_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean_sale_date(self):
        dt = self.cleaned_data.get("sale_date")
        today = timezone.localdate()
        if dt and dt > today:
            raise forms.ValidationError("Cannot record a sale for a future date.")
        if dt and dt < today - timedelta(days=1095):
            raise forms.ValidationError("Sale date is too far in the past (over 3 years ago).")
        return dt

    def clean_quantity_sold(self):
        qty = self.cleaned_data.get("quantity_sold")
        if qty is None or qty <= 0:
            raise forms.ValidationError("Quantity sold must be at least 1.")
        if qty > MAX_REALISTIC_DAILY_SALE_QTY:
            raise forms.ValidationError(
                f"Quantity ({qty}) looks unusually high for a single entry (max {MAX_REALISTIC_DAILY_SALE_QTY}). Please double-check."
            )
        return qty


class StoreProfileForm(forms.ModelForm):
    class Meta:
        model = StoreProfile
        fields = ["name", "location", "owner_name", "ma_window_days", "service_level_z", "coverage_days"]

    def clean_coverage_days(self):
        days = self.cleaned_data.get("coverage_days")
        if days is None or days < 1 or days > 30:
            raise forms.ValidationError("Days of stock to buy must be between 1 and 30 days.")
        return days


class IsoEvaluationForm(forms.ModelForm):
    class Meta:
        model = IsoEvaluation
        fields = [
            "respondent_name",
            "functional_suitability",
            "usability",
            "reliability",
            "performance_efficiency",
            "comments",
        ]
