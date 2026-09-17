"""
Package usage vs frozen module rates for cancellation settlement (Section 1).

Aligns with admin Usage log: one row per plan.features entry, limits from the
subscription snapshot, and usage from TenantUsage (calls/docs/tokens) plus
call-duration minutes for outbound/inbound when the limit unit is minutes.

**Amount remaining** per feature uses the **frozen catalog `base_price_usd`**
(from the same snapshot as Usage log): per-unit types multiply unused units ×
base; flat / per_month prorate base by unused ÷ allocated capacity.
"""
from __future__ import annotations

import logging
from calendar import monthrange
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.tenant import Tenant
from app.models.tenant_usage import TenantUsage
from app.models.usage_log_order import UsageLogOrder
from app.services.usage_log_order_service import (
    resolve_frozen_rates_for_settlement,
    thin_rates_from_catalog_snapshot,
)
from app.utils.plan_limits import _DEFAULT_LIMIT_UNITS

logger = logging.getLogger(__name__)


def _stripe_invoice_id_from_charge(stripe_module: Any, charge_id: Optional[str]) -> Optional[str]:
    """Resolve Stripe invoice id (in_...) for a charge, for matching usage_log_orders."""
    if not stripe_module or not charge_id or not str(charge_id).strip().startswith("ch_"):
        return None
    try:
        ch = stripe_module.Charge.retrieve(str(charge_id).strip())
        d = ch if isinstance(ch, dict) else ch.to_dict()
        inv = d.get("invoice")
        if isinstance(inv, str) and inv.startswith("in_"):
            return inv
        if isinstance(inv, dict):
            iid = inv.get("id")
            if isinstance(iid, str) and iid.startswith("in_"):
                return iid
    except Exception as ex:
        logger.debug("Charge.retrieve for settlement frozen rates: %s", ex)
    return None


def _usd_to_cents(x: float) -> int:
    return int(round(float(x) * 100))


def _normalize_limit_unit(raw: Any, default: str) -> str:
    u = (str(raw or "").strip().lower()) or default
    if u in ("minutes", "minute", "min", "mins"):
        return "minutes"
    if u in ("calls", "call"):
        return "calls"
    if u in ("tokens", "token"):
        return "tokens"
    if u in ("imports", "documents", "document", "docs"):
        return "documents"
    if u in ("campaigns", "campaign"):
        return "campaigns"
    if u in ("leads", "lead"):
        return "leads"
    if u in ("messages", "message"):
        return "messages"
    if u in ("emails", "email"):
        return "emails"
    if u in ("lists", "list"):
        return "lists"
    return default


def remaining_amount_cents_from_frozen_base(
    rate_row: Dict[str, Any],
    *,
    unused_units: Optional[float],
    allocated: int,
) -> Tuple[Optional[int], Optional[float], str]:
    """
    Remaining $ for this feature line using **frozen** ``base_price_usd`` only
    (same field as Usage log “Cat. base”).
    """
    base = float(rate_row.get("base_price_usd") or 0)
    if base <= 0:
        return None, None, "no_frozen_base"
    if unused_units is None or allocated <= 0:
        return None, base, "no_unused_qty"
    pu = (rate_row.get("price_unit") or "flat").strip().lower()
    unused = max(0.0, float(unused_units))
    if pu in ("per_minute", "per_min", "minute", "minutes", "per_call", "call", "calls", "per_unit", "unit", "units"):
        return max(0, _usd_to_cents(unused * base)), base, "unused_times_frozen_base"
    return max(0, _usd_to_cents((unused / float(allocated)) * base)), base, "prorated_frozen_base_by_unused_share"


def _calendar_month_bounds(when: datetime) -> Tuple[datetime, datetime]:
    start = when.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    _, last = monthrange(when.year, when.month)
    end = when.replace(day=last, hour=23, minute=59, second=59, microsecond=999999)
    return start, end


def _subscription_period_bounds(stripe_module: Any, sub_id: str) -> Optional[Tuple[datetime, datetime]]:
    if not stripe_module or not sub_id.startswith("sub_"):
        return None
    try:
        sub = stripe_module.Subscription.retrieve(sub_id)
        d = sub if isinstance(sub, dict) else sub.to_dict()
        cs = d.get("current_period_start")
        ce = d.get("current_period_end")
        if cs is None or ce is None:
            return None
        start = datetime.utcfromtimestamp(int(cs))
        end = datetime.utcfromtimestamp(int(ce))
        return start, end
    except Exception as ex:
        logger.debug("subscription period fetch failed: %s", ex)
        return None


def _aggregate_calls(
    db: Session,
    tenant_id: Any,
    start: datetime,
    end: datetime,
    direction: Optional[str],
) -> Tuple[float, int]:
    filters = [
        Call.tenant_id == tenant_id,
        Call.created_at >= start,
        Call.created_at <= end,
    ]
    if direction:
        filters.append(Call.direction == direction)
    terminal = ("completed", "no_answer", "busy", "failed", "voicemail")
    legacy_talk = case(
        (
            (Call.status == "completed")
            & Call.started_at.isnot(None)
            & Call.duration.isnot(None)
            & (Call.duration > 0),
            Call.duration,
        ),
        else_=0,
    )
    billable = func.coalesce(Call.twilio_billable_duration_sec, legacy_talk)
    q = db.query(
        func.coalesce(func.sum(billable), 0),
        func.count(Call.id),
    ).filter(and_(*filters), Call.status.in_(terminal))
    row = q.one()
    secs = float(row[0] or 0)
    cnt = int(row[1] or 0)
    return secs, cnt


def _tenant_usage_calls_for_month(db: Session, tenant_id: Any, month_year: str) -> int:
    u = (
        db.query(TenantUsage)
        .filter(TenantUsage.tenant_id == tenant_id, TenantUsage.month_year == month_year)
        .first()
    )
    return int(u.calls_count or 0) if u else 0


def _used_for_limit_unit(unit: str, cu: Dict[str, Any], feature_key: Optional[str] = None) -> Optional[int]:
    """Mirror frontend usedForLimitUnit; prefers cu['features'] from registry when present."""
    feats = cu.get("features") if isinstance(cu.get("features"), dict) else None
    if feature_key and feats and feature_key in feats:
        try:
            return int(feats[feature_key])
        except (TypeError, ValueError):
            pass
    u = unit.lower()
    if feature_key in ("outbound_calling", "inbound_calling", "ivr_mode") and feats:
        if feature_key in feats:
            try:
                return int(feats[feature_key])
            except (TypeError, ValueError):
                pass
    if u in ("calls", "call"):
        if feature_key in ("inbound_calling", "ivr_mode"):
            return 0
        return int(cu.get("calls_used") or 0)
    if u in ("tokens", "token"):
        return int(cu.get("tokens_used") or 0)
    if u in ("imports", "documents", "document", "docs"):
        return int(cu.get("documents_used") or 0)
    if u in ("campaigns", "campaign"):
        if feats and "campaigns" in feats:
            return int(feats["campaigns"])
    if u in ("leads", "lead"):
        if feats and "lead_management" in feats:
            return int(feats["lead_management"])
    if u in ("lists", "list"):
        if feats and "lists" in feats:
            return int(feats["lists"])
    if u in ("messages", "message") and feats and "whatsapp" in feats:
        return int(feats["whatsapp"])
    if u in ("emails", "email") and feats and "bulk_email" in feats:
        return int(feats["bulk_email"])
    return None


def _builder_line_for(merged_lines: List[Dict[str, Any]], fk: str) -> Dict[str, Any]:
    for x in merged_lines or []:
        if x.get("feature_key") == fk:
            return dict(x)
    return {}


def _catalog_label(catalog: Optional[Dict[str, Any]], fk: str) -> str:
    if not isinstance(catalog, dict):
        return fk.replace("_", " ").title()
    feats = catalog.get("features")
    if not isinstance(feats, dict):
        return fk.replace("_", " ").title()
    row = feats.get(fk)
    if isinstance(row, dict):
        lab = (row.get("label") or "").strip()
        if lab:
            return lab
    return fk.replace("_", " ").title()


def _limit_used_metrics(
    feature_key: str,
    merged_fl: Dict[str, Any],
    purchased_lines: List[Dict[str, Any]],
    cu: Dict[str, Any],
    plan_cap: Dict[str, int],
    *,
    outbound_secs: float,
    inbound_secs: float,
    outbound_calls_period: int,
    inbound_calls_period: int,
    period_source: str,
    month_key: str,
    db: Session,
    tenant_id: Any,
) -> Tuple[int, Optional[float], str, str]:
    """
    Port of adminPlanUsageHelpers.limitUsedMetrics (+ minutes voice path).
    Returns (limitNum, used_units or None if unknown, limit_unit_for_display, usage_source).
    """
    fl = merged_fl.get(feature_key) if isinstance(merged_fl, dict) else None
    line = _builder_line_for(purchased_lines, feature_key)

    limit_num = 0
    if isinstance(fl, dict) and int(fl.get("value") or 0) > 0:
        limit_num = int(fl["value"])
    elif line.get("data_limit") is not None and int(line.get("data_limit") or 0) > 0:
        limit_num = int(line["data_limit"])

    if limit_num <= 0 and plan_cap.get("max_calls_per_month", 0) > 0:
        if feature_key in ("outbound_calling", "inbound_calling"):
            limit_num = int(plan_cap["max_calls_per_month"])

    fl_unit = (fl.get("unit") if isinstance(fl, dict) else None) or ""
    fallback = _DEFAULT_LIMIT_UNITS.get(feature_key, "units")
    unit_for_usage = str(fl_unit or fallback).strip()
    if limit_num > 0 and not unit_for_usage.strip() and feature_key in ("outbound_calling", "inbound_calling"):
        unit_for_usage = "calls"

    nu = _normalize_limit_unit(unit_for_usage, fallback)

    used_units: Optional[float] = None
    usage_source = "not_tracked"

    if limit_num <= 0:
        return 0, None, nu, "no_limit"

    if feature_key == "outbound_calling" and nu == "minutes":
        used_units = max(0.0, outbound_secs / 60.0)
        usage_source = "calls.duration_sum"
    elif feature_key == "inbound_calling" and nu == "minutes":
        used_units = max(0.0, inbound_secs / 60.0)
        usage_source = "calls.duration_sum"
    elif nu == "calls" and feature_key in ("outbound_calling", "inbound_calling"):
        direction = "outbound" if feature_key == "outbound_calling" else "inbound"
        if period_source == "stripe_subscription":
            used_units = float(outbound_calls_period if direction == "outbound" else inbound_calls_period)
            usage_source = "calls_table_count"
        elif period_source == "calendar_month_utc":
            call_n = outbound_calls_period if direction == "outbound" else inbound_calls_period
            tu = _tenant_usage_calls_for_month(db, tenant_id, month_key)
            used_units = float(max(call_n, tu))
            usage_source = "max(calls_table_count,tenant_usage_month)"
    else:
        n = _used_for_limit_unit(nu, cu, feature_key)
        if n is not None:
            used_units = float(n)
            feats = cu.get("features") if isinstance(cu.get("features"), dict) else None
            usage_source = "registry_features" if feats else "tenant_usage_month"
        else:
            used_units = None
            usage_source = "not_tracked"

    if used_units is not None:
        used_units = min(used_units, float(limit_num))

    return limit_num, used_units, nu, usage_source


def build_usage_package_estimate(
    db: Session,
    tenant: Tenant,
    *,
    stripe_module: Any,
    stripe_remaining_refundable_cents: Optional[int] = None,
    settlement_charge_id: Optional[str] = None,
) -> Dict[str, Any]:
    from app.api.admin.billing import plan_purchased_usage_for_tenant

    now = datetime.utcnow()
    sub_id = (tenant.stripe_subscription_id or "").strip()
    period = _subscription_period_bounds(stripe_module, sub_id)
    if period:
        period_start, period_end = period
        period_source = "stripe_subscription"
        if now < period_end:
            period_end = min(now, period_end)
    else:
        period_start, period_end = _calendar_month_bounds(now)
        period_source = "calendar_month_utc"

    out_secs, out_cnt = _aggregate_calls(db, tenant.id, period_start, period_end, "outbound")
    in_secs, in_cnt = _aggregate_calls(db, tenant.id, period_start, period_end, "inbound")

    inv_for_order = _stripe_invoice_id_from_charge(stripe_module, settlement_charge_id)
    rates, rates_meta, economics_note, catalog_snap, matched_usage_log_order_id = resolve_frozen_rates_for_settlement(
        db,
        tenant,
        stripe_invoice_id=inv_for_order,
    )
    pu = plan_purchased_usage_for_tenant(db, tenant)
    purchased = pu.get("purchased") or {}
    merged_fl = purchased.get("feature_limits") or {}
    if not isinstance(merged_fl, dict):
        merged_fl = {}
    purchased_lines = purchased.get("builder_line_items") or []
    if not isinstance(purchased_lines, list):
        purchased_lines = []

    plan_row = pu.get("plan") or {}
    plan_cap = {
        "max_calls_per_month": int(plan_row.get("max_calls_per_month") or 0),
        "max_documents": int(plan_row.get("max_documents") or 0),
    }

    raw_features = plan_row.get("features")
    if isinstance(raw_features, list) and len(raw_features) > 0:
        feature_keys = [str(x).strip() for x in raw_features if str(x).strip()]
    else:
        feature_keys = sorted(
            {str(x.get("feature_key")).strip() for x in purchased_lines if x.get("feature_key")}
        )

    cu = pu.get("current_usage") or {}
    if not isinstance(cu, dict):
        cu = {}
    month_key = str(cu.get("month") or period_start.strftime("%Y-%m"))

    lines: List[Dict[str, Any]] = []
    total_remaining_cents = 0

    for fk in feature_keys:
        limit_num, used_units, limit_unit, usage_source = _limit_used_metrics(
            fk,
            merged_fl,
            purchased_lines,
            cu,
            plan_cap,
            outbound_secs=out_secs,
            inbound_secs=in_secs,
            outbound_calls_period=out_cnt,
            inbound_calls_period=in_cnt,
            period_source=period_source,
            month_key=month_key,
            db=db,
            tenant_id=tenant.id,
        )

        label = _catalog_label(catalog_snap, fk)

        if limit_num <= 0:
            lines.append(
                {
                    "feature_key": fk,
                    "label": label,
                    "skipped": True,
                    "reason": "no_positive_limit",
                }
            )
            continue

        unused_units: Optional[float] = None
        if used_units is not None:
            unused_units = max(0.0, float(limit_num) - used_units)

        rate_row = rates.get(fk) if isinstance(rates.get(fk), dict) else {}
        if not isinstance(rate_row, dict):
            rate_row = {}

        rem_cents, frozen_base, basis = remaining_amount_cents_from_frozen_base(
            rate_row,
            unused_units=unused_units,
            allocated=limit_num,
        )
        if rem_cents is not None:
            total_remaining_cents += rem_cents

        lines.append(
            {
                "feature_key": fk,
                "label": label,
                "allocated": limit_num,
                "limit_unit": limit_unit,
                "used_units": None if used_units is None else round(used_units, 4),
                "unused_units": None if unused_units is None else round(unused_units, 4),
                "usage_source": usage_source,
                "catalog_price_unit": rate_row.get("price_unit"),
                "frozen_base_price_usd": frozen_base if frozen_base is not None and frozen_base > 0 else None,
                "amount_remaining_cents": rem_cents,
                "amount_remaining_basis": basis,
            }
        )

    cap = int(stripe_remaining_refundable_cents) if stripe_remaining_refundable_cents is not None else None
    suggested = total_remaining_cents
    warn: Optional[str] = None
    if cap is not None and suggested > cap:
        warn = (
            f"Total remaining from frozen module base ({suggested}¢) exceeds Stripe remaining refundable ({cap}¢). "
            "Use Stripe as the hard ceiling for refunds."
        )
        suggested = cap

    return {
        "computed_at": now.isoformat() + "Z",
        "period": {
            "source": period_source,
            "start": period_start.isoformat() + "Z",
            "end": period_end.isoformat() + "Z",
        },
        "economics_note": economics_note,
        "rates_frozen_meta": rates_meta,
        "matched_usage_log_order_id": matched_usage_log_order_id,
        "stripe_invoice_id_for_rates": inv_for_order,
        "lines": lines,
        "totals": {
            "total_remaining_module_base_cents": total_remaining_cents,
        },
        "reconciliation": {
            "stripe_remaining_refundable_cents": cap,
            "suggested_unused_refund_ceiling_cents": suggested,
            "warning": warn,
        },
        "usage_log_admin_path": f"/admin/usage-log/{tenant.id}",
    }


def build_usage_log_mirror_for_settlement(
    db: Session,
    tenant: Tenant,
    *,
    stripe_module: Any,
    settlement_charge_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Same economics as Admin -> Usage log detail: frozen plan + ``package_pool_estimate``
    and footer Σ used / Σ remaining (package sell pool proration).
    """
    from app.api.admin.billing import plan_purchased_usage_for_tenant
    from app.services.usage_log_package_pool import package_pool_estimate_for_usage_log

    now = datetime.utcnow()
    inv_for_order = _stripe_invoice_id_from_charge(stripe_module, settlement_charge_id)
    rates, rates_meta, econ_note, cat_snap, matched_order_id = resolve_frozen_rates_for_settlement(
        db,
        tenant,
        stripe_invoice_id=inv_for_order,
        stripe_subscription_id=(tenant.stripe_subscription_id or "").strip() or None,
    )

    order_row: Optional[UsageLogOrder] = None
    if matched_order_id:
        try:
            uid = UUID(str(matched_order_id))
            order_row = db.query(UsageLogOrder).filter(UsageLogOrder.id == uid).first()
        except (ValueError, TypeError):
            order_row = None

    frozen_override: Optional[Dict[str, Any]] = None
    if order_row is not None and isinstance(getattr(order_row, "frozen_plan_snapshot", None), dict):
        frozen_override = dict(order_row.frozen_plan_snapshot)

    pu = plan_purchased_usage_for_tenant(db, tenant, snapshot_override=frozen_override, for_usage_log=True)
    purchased = pu.get("purchased") or {}
    snap_plan = purchased.get("snapshot") if isinstance(purchased.get("snapshot"), dict) else {}

    list_m = snap_plan.get("list_price_monthly")
    eff_m = snap_plan.get("price_monthly")
    pricing_at_purchase = {
        "list_price_monthly": float(list_m) if isinstance(list_m, (int, float)) else None,
        "effective_price_monthly": float(eff_m) if isinstance(eff_m, (int, float)) else None,
        "billing_period_months": snap_plan.get("billing_period_months"),
        "currency": "USD",
    }

    rates_for_pool: Dict[str, Any] = dict(rates or {})
    if isinstance(cat_snap, dict) and cat_snap:
        from_cat = thin_rates_from_catalog_snapshot(cat_snap)
        if from_cat:
            rates_for_pool = from_cat

    pool = package_pool_estimate_for_usage_log(pu, rates_for_pool)

    sum_used = 0
    sum_rem = 0
    any_u = False
    any_r = False
    byf = pool.get("by_feature") if isinstance(pool, dict) else None
    if isinstance(byf, dict):
        for v in byf.values():
            if not isinstance(v, dict):
                continue
            uc = v.get("used_cents")
            rc = v.get("remaining_cents")
            if uc is not None:
                sum_used += int(uc)
                any_u = True
            if rc is not None:
                sum_rem += int(rc)
                any_r = True

    invoice_amount_usd: Optional[float] = None
    inv_currency = "USD"
    if order_row is not None and getattr(order_row, "amount_cents", None) is not None:
        try:
            invoice_amount_usd = round(int(order_row.amount_cents) / 100.0, 2)
        except (TypeError, ValueError):
            invoice_amount_usd = None
        ic = getattr(order_row, "currency", None) or "usd"
        inv_currency = str(ic).strip().upper() or "USD"

    return {
        "computed_at": now.isoformat() + "Z",
        "matched_usage_log_order_id": matched_order_id,
        "rates_frozen_meta": rates_meta,
        "economics_note": econ_note,
        "purchased_snapshot": snap_plan or None,
        "pricing_at_purchase": pricing_at_purchase,
        "invoice_amount_usd": invoice_amount_usd,
        "invoice_currency": inv_currency,
        "package_pool_estimate": pool,
        "sum_used_cents_est": sum_used if any_u else None,
        "sum_remaining_cents_est": sum_rem if any_r else None,
    }
