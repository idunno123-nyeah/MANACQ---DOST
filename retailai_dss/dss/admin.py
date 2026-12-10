from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User

from .models import (
    DeliveryDiscrepancyReport,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesTransaction,
    SpecialOccasion,
    StaffProfile,
    StockMovement,
    Supplier,
)

admin.site.site_header = "RetailAI DSS — Store Database"
admin.site.site_title = "RetailAI DSS Admin"
admin.site.index_title = "Store Tables"

# Hide unused Django Groups table
admin.site.unregister(Group)


class StaffProfileInline(admin.StackedInline):
    model = StaffProfile
    can_delete = False
    verbose_name = "Store Role"


class UserAdmin(BaseUserAdmin):
    inlines = [StaffProfileInline]


admin.site.unregister(User)
admin.site.register(User, UserAdmin)


class PurchaseOrderItemInline(admin.TabularInline):
    model = PurchaseOrderItem
    extra = 0
    fields = ("product", "quantity_ordered", "quantity_received", "unit_cost", "subtotal")
    readonly_fields = ("subtotal",)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_person", "contact_number", "default_lead_time_days", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "contact_person", "contact_number")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "sku",
        "name",
        "category",
        "supplier",
        "unit_label",
        "unit_cost",
        "selling_price",
        "current_stock",
        "lead_time_days",
        "is_active",
    )
    list_filter = ("category", "supplier", "is_active")
    search_fields = ("sku", "name")


@admin.register(SalesTransaction)
class SalesTransactionAdmin(admin.ModelAdmin):
    list_display = ("sale_date", "product", "quantity_sold", "unit_price", "total_amount", "source", "is_voided")
    list_filter = ("source", "is_voided", "sale_date")
    search_fields = ("product__sku", "product__name")
    date_hierarchy = "sale_date"


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("created_at", "product", "movement_type", "quantity_delta", "balance_after", "reference_note")
    list_filter = ("movement_type",)
    search_fields = ("product__sku", "product__name", "reference_note")


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = ("po_number", "supplier_name", "order_date", "status", "total_estimated_cost", "received_at")
    list_filter = ("status", "order_date")
    search_fields = ("po_number", "supplier_name")
    inlines = [PurchaseOrderItemInline]


@admin.register(DeliveryDiscrepancyReport)
class DeliveryDiscrepancyReportAdmin(admin.ModelAdmin):
    list_display = (
        "report_number",
        "purchase_order",
        "supplier",
        "reason",
        "variance_qty",
        "variance_value",
        "status",
        "reported_at",
    )
    list_filter = ("status", "reason")
    search_fields = ("report_number", "purchase_order__po_number", "notes")


@admin.register(SpecialOccasion)
class SpecialOccasionAdmin(admin.ModelAdmin):
    list_display = ("name", "occasion_date", "impact_level", "is_recurring", "notes")
    list_filter = ("impact_level", "is_recurring")
    search_fields = ("name",)
