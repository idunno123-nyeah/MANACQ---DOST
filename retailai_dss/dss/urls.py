from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("set-language/", views.set_language_view, name="set_language"),
    path("", views.dashboard_view, name="dashboard"),
    path("sales/", views.sales_view, name="sales"),
    path("sales/void/<int:sale_id>/", views.void_sale_view, name="void_sale"),
    path("sales/sample-csv/", views.download_sample_csv, name="download_sample_csv"),
    path("sales/export-csv/", views.export_sales_csv, name="export_sales_csv"),
    path("inventory/", views.inventory_view, name="inventory"),
    path("inventory/update-price/<int:product_id>/", views.update_product_price_view, name="update_product_price"),
    path("analytics/", views.analytics_view, name="analytics"),
    path("notifications/", views.notifications_view, name="notifications"),
    path("replenishment/", views.replenishment_view, name="replenishment"),
    path("replenishment/inspect/<int:product_id>/", views.inspect_ai_json, name="inspect_ai_json"),
    path("suppliers/", views.suppliers_view, name="suppliers"),
    path("purchase-orders/<int:po_id>/print/", views.po_print_view, name="po_print"),
    path("purchase-orders/<int:po_id>/discrepancy-report/", views.discrepancy_report_view, name="discrepancy_report"),
    path("settings/", views.settings_view, name="settings"),
]
