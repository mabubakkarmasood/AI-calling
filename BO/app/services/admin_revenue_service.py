"""Admin revenue overview - MRR from tenant snapshots, package drill-down, addon totals."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.addon_order import AddonOrder
from app.models.chat_token_addon_purchase import ChatTokenAddonPurchase
from app.models.plan import Plan
from app.models.tenant import Tenant
from app.models.usage_log_order import UsageLogOrder
from app.models.user import User
from app.utils.name_split import split_full_name


def _builder_lines_monthly_total(snap: dict) -> float:
    """Sum builder sell prices when snapshot has line items but no headline price."""
    bl = snap.get("builder_line_items") or []
    if not isinstance(bl, list):
        return 0.0
    total = 0.0
    for item in bl:
        if not isinstance(item, dict):
            continue
        for key in ("sell_price", "line_price", "price"):
            try:
                val = float(item.get(key) or 0)
            except (TypeError, ValueError):
                val = 0.0
            if val > 0:
                total += val
                break
    return total


def _mrr_from_snapshot(snap: Optional[dict], plan: Optional[Plan]) -> float:
    """
    Monthly recurring revenue for one tenant.

    ``price_monthly`` in subscription snapshots is the effective $/month rate
    (checkout + Stripe sync), not the full multi-month invoice total.
    """
    if snap:
        try:
            monthly = float(snap.get("price_monthly") or 0)
        except (TypeError, ValueError):
            monthly = 0.0
        if monthly > 0:
            return monthly
        builder_total = _builder_lines_monthly_total(snap)
        if builder_total > 0:
            return builder_total
        try:
            list_m = float(snap.get("list_price_monthly") or 0)
        except (TypeError, ValueError):
            list_m = 0.0
        if list_m > 0:
            return list_m
    if plan:
        try:
            return float(plan.price_monthly or 0)
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def _snapshot_mrr(tenant: Tenant, plan: Optional[Plan]) -> float:
    snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
    return _mrr_from_snapshot(snap, plan)


def _latest_active_order_mrr_by_tenant(db: Session) -> dict[Any, float]:
    """Fallback MRR from latest active usage_log_order when tenant snapshot has no price."""
    orders = (
        db.query(UsageLogOrder)
        .filter(UsageLogOrder.status == "active")
        .order_by(UsageLogOrder.tenant_id, UsageLogOrder.occurred_at.desc())
        .all()
    )
    out: dict[Any, float] = {}
    for order in orders:
        if order.tenant_id in out:
            continue
        frozen = order.frozen_plan_snapshot if isinstance(order.frozen_plan_snapshot, dict) else {}
        mrr = _mrr_from_snapshot(frozen, None)
        if mrr <= 0 and order.amount_cents:
            try:
                months = int(frozen.get("billing_period_months") or 1)
            except (TypeError, ValueError):
                months = 1
            if months < 1:
                months = 1
            mrr = (order.amount_cents / 100.0) / months
        if mrr > 0:
            out[order.tenant_id] = mrr
    return out


def _tenant_mrr(
    tenant: Tenant,
    plan: Optional[Plan],
    *,
    order_fallback: Optional[dict[Any, float]] = None,
) -> float:
    if not tenant.is_active:
        return 0.0
    mrr = _snapshot_mrr(tenant, plan)
    if mrr > 0:
        return mrr
    if order_fallback and tenant.id in order_fallback:
        return float(order_fallback[tenant.id] or 0)
    return 0.0


def _daily_revenue_stats(db: Session) -> dict[str, Any]:
    now = datetime.utcnow()
    day_start = datetime(now.year, now.month, now.day)

    package_cents = (
        db.query(func.coalesce(func.sum(UsageLogOrder.amount_cents), 0))
        .filter(
            UsageLogOrder.occurred_at >= day_start,
            UsageLogOrder.amount_cents.isnot(None),
        )
        .scalar()
        or 0
    )
    package_revenue = round(float(package_cents) / 100.0, 2)

    addon_revenue = 0.0
    for line in _collect_deduped_addon_lines(db):
        occurred = line.get("occurred_at")
        if occurred and occurred >= day_start:
            addon_revenue += float(line.get("amount") or 0)

    addon_revenue = round(addon_revenue, 2)
    return {
        "daily_revenue": round(package_revenue + addon_revenue, 2),
        "daily_package_revenue": package_revenue,
        "daily_addon_revenue": addon_revenue,
        "revenue_today_date": day_start.date().isoformat(),
    }


def _plan_display_name(slug: str, plan: Optional[Plan], snapshot: Optional[dict]) -> str:
    if snapshot and snapshot.get("plan_name"):
        return str(snapshot["plan_name"])
    if plan and plan.name:
        return plan.name
    return slug.replace("_", " ").replace("-", " ").strip().title() or slug


def _plan_status(slug: str, plan: Optional[Plan]) -> str:
    if plan is None:
        return "deleted"
    return "active" if plan.is_active else "deactivated"


def _primary_users_by_tenant(db: Session, tenant_ids: list) -> dict[Any, User]:
    if not tenant_ids:
        return {}
    users = (
        db.query(User)
        .filter(User.tenant_id.in_(tenant_ids), User.role == "admin")
        .order_by(User.tenant_id, User.created_at.asc())
        .all()
    )
    out: dict[Any, User] = {}
    for user in users:
        if user.tenant_id not in out:
            out[user.tenant_id] = user
    return out


def _collect_deduped_addon_lines(
    db: Session,
    *,
    tenant_id: Any | None = None,
) -> list[dict[str, Any]]:
    """
    One revenue line per paid checkout.

    Chat token checkouts write both addon_orders and chat_token_addon_purchases
    with the same stripe_session_id - count AddonOrder only when both exist.
    """
    order_q = db.query(AddonOrder).filter(AddonOrder.status == "paid")
    if tenant_id is not None:
        order_q = order_q.filter(AddonOrder.tenant_id == tenant_id)
    orders = order_q.all()

    session_ids = {o.stripe_session_id for o in orders if o.stripe_session_id}

    lines: list[dict[str, Any]] = []
    for order in orders:
        lines.append(
            {
                "id": str(order.id),
                "kind": "addon",
                "stripe_session_id": order.stripe_session_id,
                "tenant_id": order.tenant_id,
                "addon_slug": order.addon_slug or "unknown",
                "addon_name": order.addon_name or order.addon_slug or "unknown",
                "feature_key": order.feature_key or "",
                "amount": round((order.amount_cents or 0) / 100.0, 2),
                "occurred_at": order.occurred_at,
                "credit_amount": order.credit_amount,
                "pack_quantity": order.pack_quantity,
            }
        )

    token_q = db.query(ChatTokenAddonPurchase)
    if tenant_id is not None:
        token_q = token_q.filter(ChatTokenAddonPurchase.tenant_id == tenant_id)
    for purchase in token_q.all():
        sid = purchase.stripe_session_id
        if sid and sid in session_ids:
            continue
        label = (
            f"Chat tokens ({purchase.token_amount:,})"
            if purchase.token_amount
            else (purchase.addon_slug or "chat-tokens")
        )
        lines.append(
            {
                "id": str(purchase.id),
                "kind": "chat_tokens",
                "stripe_session_id": sid,
                "tenant_id": purchase.tenant_id,
                "addon_slug": purchase.addon_slug or "chat-tokens",
                "addon_name": label,
                "feature_key": "embed_chat_widget",
                "amount": round((purchase.amount_cents or 0) / 100.0, 2),
                "occurred_at": purchase.created_at,
                "credit_amount": purchase.token_amount,
                "pack_quantity": None,
            }
        )

    lines.sort(key=lambda row: row.get("occurred_at") or datetime.min, reverse=True)
    return lines


def _iso_dt(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _package_history_for_tenant(db: Session, tenant: Tenant) -> list[dict[str, Any]]:
    """Past package purchases from usage_log_orders (frozen snapshot per payment)."""
    plans = {p.slug: p for p in db.query(Plan).all()}
    orders = (
        db.query(UsageLogOrder)
        .filter(UsageLogOrder.tenant_id == tenant.id)
        .order_by(UsageLogOrder.occurred_at.desc())
        .all()
    )
    current_slug = (tenant.subscription_plan or "free").strip() or "free"
    rows: list[dict[str, Any]] = []
    for order in orders:
        frozen = order.frozen_plan_snapshot if isinstance(order.frozen_plan_snapshot, dict) else {}
        plan_slug = (
            (frozen.get("plan_slug") or frozen.get("slug") or "").strip()
            or current_slug
        )
        plan = plans.get(plan_slug)
        plan_name = (frozen.get("plan_name") or "").strip() or _plan_display_name(plan_slug, plan, frozen or None)

        try:
            period_price = float(frozen.get("price_monthly") or 0)
        except (TypeError, ValueError):
            period_price = 0.0
        try:
            months = int(frozen.get("billing_period_months") or 1)
        except (TypeError, ValueError):
            months = 1
        if months < 1:
            months = 1

        mrr = round(_mrr_from_snapshot(frozen, plan), 2)
        if mrr <= 0 and order.amount_cents:
            mrr = round((order.amount_cents / 100.0) / months, 2)
        amount_paid = (
            round((order.amount_cents or 0) / 100.0, 2)
            if order.amount_cents is not None
            else round(period_price, 2)
        )
        order_status = (order.status or "active").strip().lower()

        rows.append(
            {
                "id": str(order.id),
                "order_label": order.order_label,
                "stripe_invoice_id": order.stripe_invoice_id,
                "plan": plan_slug,
                "plan_name": plan_name,
                "plan_status": _plan_status(plan_slug, plan),
                "period_price": round(period_price, 2),
                "billing_period_months": months,
                "mrr": mrr,
                "amount_paid": amount_paid,
                "status": order_status,
                "occurred_at": _iso_dt(order.occurred_at),
                "is_current": plan_slug == current_slug and order_status == "active",
            }
        )
    return rows


def build_revenue_overview(db: Session) -> dict[str, Any]:
    plans = db.query(Plan).all()
    plan_by_slug = {p.slug: p for p in plans}

    tenants = db.query(Tenant).all()
    churned = sum(1 for t in tenants if not t.is_active)
    active_count = sum(1 for t in tenants if t.is_active)

    packages: dict[str, dict[str, Any]] = {}
    order_mrr_fallback = _latest_active_order_mrr_by_tenant(db)

    for tenant in tenants:
        slug = (tenant.subscription_plan or "free").strip() or "free"
        plan = plan_by_slug.get(slug)
        snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None

        if slug not in packages:
            packages[slug] = {
                "plan": slug,
                "plan_name": _plan_display_name(slug, plan, snap),
                "status": _plan_status(slug, plan),
                "count": 0,
                "active_count": 0,
                "revenue": 0.0,
            }

        bucket = packages[slug]
        bucket["count"] += 1
        if tenant.is_active:
            bucket["active_count"] += 1
            bucket["revenue"] += _tenant_mrr(tenant, plan, order_fallback=order_mrr_fallback)

    plan_distribution = sorted(
        [
            {
                "plan": slug,
                "plan_name": data["plan_name"],
                "status": data["status"],
                "count": data["count"],
                "active_count": data["active_count"],
                "revenue": round(data["revenue"], 2),
            }
            for slug, data in packages.items()
        ],
        key=lambda x: (-x["revenue"], -x["active_count"], x["plan_name"].lower()),
    )

    mrr = round(sum(p["revenue"] for p in plan_distribution), 2)
    daily = _daily_revenue_stats(db)

    return {
        "mrr": mrr,
        "arr": round(mrr * 12, 2),
        **daily,
        "total_active_tenants": active_count,
        "churned_tenants": churned,
        "churn_rate": round(churned / max(active_count + churned, 1) * 100, 1),
        "plan_distribution": plan_distribution,
        "addon_revenue": build_addon_revenue(db),
    }


def list_package_tenants(db: Session, plan_slug: str) -> dict[str, Any]:
    slug = (plan_slug or "").strip()
    if not slug:
        return {"plan": slug, "plan_name": "", "status": "deleted", "tenants": []}

    plan = db.query(Plan).filter(Plan.slug == slug).first()
    tenants = (
        db.query(Tenant)
        .filter(Tenant.subscription_plan == slug)
        .order_by(Tenant.name.asc())
        .all()
    )
    primary = _primary_users_by_tenant(db, [t.id for t in tenants])
    order_fb = _latest_active_order_mrr_by_tenant(db)

    first_snap = None
    if tenants:
        snap = tenants[0].subscription_plan_snapshot
        if isinstance(snap, dict):
            first_snap = snap

    rows = []
    for tenant in tenants:
        user = primary.get(tenant.id)
        snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else {}
        try:
            period_price = float(snap.get("price_monthly") or 0)
        except (TypeError, ValueError):
            period_price = 0.0
        try:
            months = int(snap.get("billing_period_months") or 1)
        except (TypeError, ValueError):
            months = 1
        if months < 1:
            months = 1
        mrr = round(_tenant_mrr(tenant, plan, order_fallback=order_fb), 2)

        raw_name = user.full_name if user else tenant.name
        first_name, last_name = split_full_name(raw_name or "")

        rows.append(
            {
                "tenant_id": str(tenant.id),
                "tenant_name": tenant.name,
                "user_id": str(user.id) if user else None,
                "full_name": user.full_name if user else raw_name,
                "first_name": first_name,
                "last_name": last_name,
                "email": user.email if user else None,
                "is_active": bool(tenant.is_active),
                "period_price": round(period_price, 2),
                "billing_period_months": months,
                "mrr": mrr,
            }
        )

    return {
        "plan": slug,
        "plan_name": _plan_display_name(slug, plan, first_snap),
        "status": _plan_status(slug, plan),
        "tenants": rows,
    }


def build_addon_revenue(db: Session) -> list[dict[str, Any]]:
    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)

    merged: dict[str, dict[str, Any]] = {}

    def _ensure(slug: str, name: str, feature_key: str = "") -> dict[str, Any]:
        if slug not in merged:
            merged[slug] = {
                "addon_slug": slug,
                "addon_name": name or slug,
                "feature_key": feature_key,
                "purchase_count": 0,
                "total_revenue": 0.0,
                "revenue_this_month": 0.0,
            }
        return merged[slug]

    for line in _collect_deduped_addon_lines(db):
        slug = line["addon_slug"] or "unknown"
        bucket = _ensure(slug, line["addon_name"] or slug, line.get("feature_key") or "")
        amount = float(line["amount"] or 0)
        bucket["purchase_count"] += 1
        bucket["total_revenue"] = round(bucket["total_revenue"] + amount, 2)
        occurred = line.get("occurred_at")
        if occurred and occurred >= month_start:
            bucket["revenue_this_month"] = round(bucket["revenue_this_month"] + amount, 2)

    return sorted(merged.values(), key=lambda x: (-x["total_revenue"], x["addon_name"].lower()))


def _addon_totals_by_tenant(db: Session) -> dict[Any, float]:
    out: dict[Any, float] = {}
    for line in _collect_deduped_addon_lines(db):
        tid = line["tenant_id"]
        amount = float(line["amount"] or 0)
        out[tid] = round(out.get(tid, 0.0) + amount, 2)
    return out


def list_revenue_customers(db: Session, limit: Optional[int] = None) -> dict[str, Any]:
    plans = db.query(Plan).all()
    plan_by_slug = {p.slug: p for p in plans}
    tenants = db.query(Tenant).order_by(Tenant.name.asc()).all()
    addon_totals = _addon_totals_by_tenant(db)
    order_mrr_fallback = _latest_active_order_mrr_by_tenant(db)
    primary = _primary_users_by_tenant(db, [t.id for t in tenants])

    rows: list[dict[str, Any]] = []
    for tenant in tenants:
        slug = (tenant.subscription_plan or "free").strip() or "free"
        plan = plan_by_slug.get(slug)
        snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else None
        mrr = round(_tenant_mrr(tenant, plan, order_fallback=order_mrr_fallback), 2)
        addon_total = addon_totals.get(tenant.id, 0.0)
        user = primary.get(tenant.id)
        raw_name = user.full_name if user else tenant.name
        first_name, last_name = split_full_name(raw_name or "")

        rows.append(
            {
                "tenant_id": str(tenant.id),
                "tenant_name": tenant.name,
                "user_id": str(user.id) if user else None,
                "full_name": raw_name,
                "first_name": first_name,
                "last_name": last_name,
                "email": user.email if user else None,
                "is_active": bool(tenant.is_active),
                "plan": slug,
                "plan_name": _plan_display_name(slug, plan, snap),
                "plan_status": _plan_status(slug, plan),
                "mrr": mrr,
                "addon_revenue_total": addon_total,
                "total_revenue": round(mrr + addon_total, 2),
            }
        )

    rows.sort(key=lambda x: (-x["total_revenue"], -x["mrr"], (x["tenant_name"] or "").lower()))
    total = len(rows)
    if limit is not None and limit > 0:
        rows = rows[:limit]
    return {"customers": rows, "total": total}


def get_revenue_customer_detail(db: Session, tenant_id: Any) -> Optional[dict[str, Any]]:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        return None

    slug = (tenant.subscription_plan or "free").strip() or "free"
    plan = db.query(Plan).filter(Plan.slug == slug).first()
    snap = tenant.subscription_plan_snapshot if isinstance(tenant.subscription_plan_snapshot, dict) else {}

    try:
        period_price = float(snap.get("price_monthly") or 0)
    except (TypeError, ValueError):
        period_price = 0.0
    try:
        months = int(snap.get("billing_period_months") or 1)
    except (TypeError, ValueError):
        months = 1
    if months < 1:
        months = 1

    order_fb = _latest_active_order_mrr_by_tenant(db)
    mrr = round(_tenant_mrr(tenant, plan, order_fallback=order_fb), 2)
    plan_name = _plan_display_name(slug, plan, snap if snap else None)

    primary = _primary_users_by_tenant(db, [tenant.id])
    user = primary.get(tenant.id)
    raw_name = user.full_name if user else tenant.name
    first_name, last_name = split_full_name(raw_name or "")

    purchases: list[dict[str, Any]] = []
    for line in _collect_deduped_addon_lines(db, tenant_id=tenant.id):
        purchases.append(
            {
                "id": line["id"],
                "kind": line["kind"],
                "addon_slug": line["addon_slug"],
                "addon_name": line["addon_name"],
                "amount": line["amount"],
                "occurred_at": _iso_dt(line.get("occurred_at")),
                "credit_amount": line.get("credit_amount"),
                "pack_quantity": line.get("pack_quantity"),
            }
        )

    addon_merged: dict[str, dict[str, Any]] = {}
    for item in purchases:
        key = item["addon_slug"] or "unknown"
        if key not in addon_merged:
            addon_merged[key] = {
                "addon_slug": key,
                "addon_name": item["addon_name"],
                "purchase_count": 0,
                "total_revenue": 0.0,
            }
        bucket = addon_merged[key]
        bucket["purchase_count"] += 1
        bucket["total_revenue"] = round(bucket["total_revenue"] + float(item["amount"] or 0), 2)

    addon_breakdown = sorted(
        addon_merged.values(),
        key=lambda x: (-x["total_revenue"], x["addon_name"].lower()),
    )
    addon_total = round(sum(b["total_revenue"] for b in addon_breakdown), 2)

    credits = tenant.addon_credits if isinstance(tenant.addon_credits, dict) else {}

    return {
        "tenant_id": str(tenant.id),
        "tenant_name": tenant.name,
        "user_id": str(user.id) if user else None,
        "full_name": raw_name,
        "first_name": first_name,
        "last_name": last_name,
        "email": user.email if user else None,
        "is_active": bool(tenant.is_active),
        "package": {
            "plan": slug,
            "plan_name": plan_name,
            "plan_status": _plan_status(slug, plan),
            "period_price": round(period_price, 2),
            "billing_period_months": months,
            "mrr": mrr,
        },
        "package_distribution": [
            {
                "plan": slug,
                "plan_name": plan_name,
                "count": 1,
                "mrr": mrr,
            }
        ],
        "addon_revenue_total": addon_total,
        "addon_breakdown": addon_breakdown,
        "addon_purchases": purchases,
        "addon_credits": credits,
        "package_history": _package_history_for_tenant(db, tenant),
        "total_revenue": round(mrr + addon_total, 2),
    }
