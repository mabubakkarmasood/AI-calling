"""Public marketing pricing compare — admin plans + feature_module_properties only."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.feature_module_property import FeatureModuleProperty
from app.models.plan import Plan

# Keep in sync with admin feature_modules retired keys (not offered in compare).
_RETIRED_FEATURE_KEYS = frozenset({
    "customer_support_mode",
    "whatsapp",
    "chat_conversations",
    "ecommerce_orders",
})


def _plan_includes_feature(plan: Plan, feature_key: str) -> bool:
    bl = plan.builder_line_items or []
    if bl:
        return any(
            isinstance(item, dict) and item.get("feature_key") == feature_key for item in bl
        )
    features = plan.features or []
    return feature_key in features


def _website_plans_query(db: Session):
    return (
        db.query(Plan)
        .filter(Plan.is_active.is_(True), Plan.show_on_website.is_(True))
        .order_by(Plan.sort_order, Plan.price_monthly, Plan.name)
    )


def _feature_bullets(plan: Plan, limit: int = 8) -> list[str]:
    bullets: list[str] = []
    for item in plan.builder_line_items or []:
        if not isinstance(item, dict):
            continue
        label = (item.get("label") or item.get("feature_key") or "").strip()
        if label:
            bullets.append(label)
        if len(bullets) >= limit:
            return bullets
    if bullets:
        return bullets
    for key in plan.features or []:
        k = str(key).strip()
        if k:
            bullets.append(k.replace("_", " ").title())
        if len(bullets) >= limit:
            break
    return bullets


def build_public_website_packages(db: Session) -> dict:
    """Marketing homepage pricing cards — admin packages with show_on_website."""
    from app.utils.billing_period_price import compute_period_prices_snapshot
    from app.utils.billing_periods import get_snapshot_months_tuple
    from app.utils.plan_limits import enrich_plan_dict

    plans = _website_plans_query(db).all()
    vm = get_snapshot_months_tuple(db)
    packages: list[dict] = []

    for idx, p in enumerate(plans):
        bpp = getattr(p, "billing_period_pricing", None) or {}
        if not isinstance(bpp, dict):
            bpp = {}
        regular_m = float(p.price_monthly or 0)
        period_list = compute_period_prices_snapshot(regular_m, bpp, vm)
        period_sale = dict(period_list)
        enriched = enrich_plan_dict(
            {
                "name": p.name,
                "price_monthly": p.price_monthly,
                "billing_period_pricing": bpp,
                "builder_line_items": p.builder_line_items or [],
            }
        )
        sale_m = float(period_sale.get("1", regular_m))
        sale_y = period_sale.get("12") or period_sale.get("9") or period_sale.get("3")
        list_y = period_list.get("12") or period_list.get("9") or period_list.get("3")

        monthly_amt = sale_m
        yearly_amt = float(sale_y) if sale_y is not None else sale_m
        is_custom = regular_m <= 0 and sale_m <= 0

        packages.append(
            {
                "id": p.slug,
                "slug": p.slug,
                "name": p.name,
                "description": "",
                "monthly_amount": monthly_amt,
                "yearly_amount": yearly_amt,
                "is_custom_price": is_custom,
                "featured": idx == 1 and len(plans) >= 2,
                "features": _feature_bullets(p),
                "cta": "Talk to sales" if is_custom else "Get started",
                "href": "/register" if not is_custom else "/contact",
                "max_calls_per_month": enriched.get("max_calls_per_month"),
                "max_documents": enriched.get("max_documents"),
            }
        )

    return {"packages": packages}


def build_public_pricing_compare(db: Session) -> dict:
    plans = _website_plans_query(db).all()
    props = (
        db.query(FeatureModuleProperty)
        .filter(FeatureModuleProperty.is_active.is_(True))
        .order_by(
            FeatureModuleProperty.category,
            FeatureModuleProperty.sort_order,
            FeatureModuleProperty.label,
        )
        .all()
    )

    plan_columns = [{"slug": p.slug, "name": p.name} for p in plans]
    rows: list[dict] = []
    categories: list[str] = []

    for prop in props:
        if prop.feature_key in _RETIRED_FEATURE_KEYS:
            continue
        cat = (prop.category or "Other").strip() or "Other"
        if cat not in categories:
            categories.append(cat)
        rows.append(
            {
                "feature_key": prop.feature_key,
                "category": cat,
                "label": prop.label,
                "description": prop.description,
                "plans": {p.slug: _plan_includes_feature(p, prop.feature_key) for p in plans},
            }
        )

    return {
        "plans": plan_columns,
        "rows": rows,
        "categories": categories,
    }
