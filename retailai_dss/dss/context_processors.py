from .models import Product, SalesTransaction, StoreProfile, Supplier
from .services.analytics import compute_store_analytics
from .services.i18n import get_translations


def dss_globals(request):
    """Provides store profile, RBAC flags, UI language dictionary, and live alert badge counts."""
    lang = request.session.get("ui_lang", "en")
    t = get_translations(lang)

    if not request.user.is_authenticated:
        return {"ui_lang": lang, "t": t}

    store = StoreProfile.get_solo()
    profile = getattr(request.user, "staff_profile", None)
    is_owner = request.user.is_superuser or (profile.is_owner if profile else False)
    role_label = t["role_owner"] if is_owner else t["role_staff"]

    analytics = compute_store_analytics(store)
    return {
        "ui_lang": lang,
        "t": t,
        "store": store,
        "is_owner": is_owner,
        "role_label": role_label,
        "global_alert_count": analytics["low_count"],
        "global_sku_count": Product.objects.filter(is_active=True).count(),
        "global_supplier_count": Supplier.objects.filter(is_active=True).count(),
        "global_sales_count": SalesTransaction.objects.filter(is_voided=False).count(),
        "global_alerts": [
            r for r in analytics["products"] if r["status"] in ("Critical", "Low")
        ][:6],
    }
