"""Admin plans CRUD."""
import re
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.plan import Plan
from app.models.package_promotion import PackagePromotion
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action
from app.utils.plan_limits import enrich_plan_dict, merge_feature_limits_from_builder, persist_legacy_limits
from app.utils.billing_period_price import compute_period_prices_snapshot
from app.utils.billing_periods import get_snapshot_months_tuple
from app.utils.package_promotions import load_promotions_by_plan_ids, promotion_to_dict, utc_now_naive

router = APIRouter()


def _slugify_plan_name(name: str) -> str:
    s = (name or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = s.strip("-")[:50]
    return s or "plan"


def _ensure_unique_slug(db: Session, base: str) -> str:
    slug = base[:50]
    n = 0
    candidate = slug
    while db.query(Plan).filter(Plan.slug == candidate).first():
        n += 1
        suffix = f"-{n}"
        candidate = (slug[: max(0, 50 - len(suffix))] + suffix)[:50]
    return candidate


class PlanCreate(BaseModel):
    """Slug is optional; if omitted it is generated from the package name."""
    slug: Optional[str] = None
    name: str
    price_monthly: float = 0
    price_annually: Optional[float] = None
    billing_period_months: int = 1
    billing_period_pricing: Optional[Dict[str, Any]] = None
    max_calls_per_month: int = 0
    max_documents: int = 0
    features: List[str] = []
    feature_limits: Optional[Dict[str, Any]] = None
    builder_line_items: Optional[List[Dict[str, Any]]] = None


class PlanUpdate(BaseModel):
    name: Optional[str] = None
    price_monthly: Optional[float] = None
    price_annually: Optional[float] = None
    billing_period_months: Optional[int] = None
    billing_period_pricing: Optional[Dict[str, Any]] = None
    max_calls_per_month: Optional[int] = None
    max_documents: Optional[int] = None
    features: Optional[List[str]] = None
    feature_limits: Optional[Dict[str, Any]] = None
    builder_line_items: Optional[List[Dict[str, Any]]] = None
    is_active: Optional[bool] = None
    show_on_website: Optional[bool] = None
    sort_order: Optional[int] = None


def _plan_dict(p: Plan, db: Session) -> dict:
    bpp = getattr(p, "billing_period_pricing", None) or {}
    if not isinstance(bpp, dict):
        bpp = {}
    vm = get_snapshot_months_tuple(db)
    period_prices = compute_period_prices_snapshot(float(p.price_monthly or 0), bpp, vm)
    return enrich_plan_dict(
        {
            "id": str(p.id),
            "slug": p.slug,
            "name": p.name,
            "price_monthly": p.price_monthly,
            "price_annually": p.price_annually,
            "billing_period_months": getattr(p, "billing_period_months", None) or 1,
            "billing_period_pricing": bpp,
            "period_prices": period_prices,
            "max_calls_per_month": p.max_calls_per_month,
            "max_documents": p.max_documents,
            "features": p.features or [],
            "feature_limits": p.feature_limits or {},
            "builder_line_items": p.builder_line_items or [],
            "is_active": p.is_active,
            "show_on_website": bool(getattr(p, "show_on_website", False)),
            "sort_order": p.sort_order,
        }
    )


@router.get("")
def list_plans(
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    plans = db.query(Plan).order_by(Plan.sort_order, Plan.price_monthly).all()
    by_plan = load_promotions_by_plan_ids(db, [p.id for p in plans])
    now = utc_now_naive()
    out = []
    for p in plans:
        d = _plan_dict(p, db)
        d["promotions"] = [promotion_to_dict(x, now) for x in by_plan.get(str(p.id), [])]
        out.append(d)
    return out


@router.post("", status_code=201)
def create_plan(
    data: PlanCreate,
    request: Request,
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    slug_in = (data.slug or "").strip()
    if slug_in:
        if db.query(Plan).filter(Plan.slug == slug_in[:50]).first():
            raise HTTPException(status_code=400, detail=f"Plan slug '{slug_in[:50]}' already exists")
        slug = slug_in[:50]
    else:
        slug = _ensure_unique_slug(db, _slugify_plan_name(data.name))
    merged_fl = merge_feature_limits_from_builder(data.builder_line_items, data.feature_limits)
    mc, md = persist_legacy_limits(
        data.builder_line_items,
        merged_fl,
        data.max_calls_per_month,
        data.max_documents,
    )
    allowed = set(get_snapshot_months_tuple(db))
    bpm = data.billing_period_months if data.billing_period_months in allowed else 1
    bpp = data.billing_period_pricing if isinstance(data.billing_period_pricing, dict) else {}
    plan = Plan(
        slug=slug,
        name=data.name,
        price_monthly=data.price_monthly,
        price_annually=data.price_annually,
        billing_period_months=bpm,
        billing_period_pricing=bpp or None,
        max_calls_per_month=mc,
        max_documents=md,
        features=data.features,
        feature_limits=merged_fl,
        builder_line_items=data.builder_line_items or [],
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    log_admin_action(db, admin.id, admin.email, "plan.create", "plan", str(plan.id),
                     {"slug": slug}, request.client.host if request.client else None)
    return {"id": str(plan.id), "slug": plan.slug}


@router.put("/{plan_id}")
def update_plan(
    plan_id: UUID,
    data: PlanUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    plan = db.query(Plan).filter(Plan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    changes = data.model_dump(exclude_unset=True)
    if "billing_period_months" in changes:
        bpm = changes["billing_period_months"]
        allowed = set(get_snapshot_months_tuple(db))
        if bpm not in allowed:
            raise HTTPException(
                status_code=400,
                detail="billing_period_months must be one of the configured billing periods",
            )
    if "billing_period_pricing" in changes and changes["billing_period_pricing"] is not None:
        if not isinstance(changes["billing_period_pricing"], dict):
            raise HTTPException(status_code=400, detail="billing_period_pricing must be an object")
    for k, v in changes.items():
        setattr(plan, k, v)
    merged_fl = merge_feature_limits_from_builder(plan.builder_line_items, plan.feature_limits)
    plan.feature_limits = merged_fl
    mc, md = persist_legacy_limits(
        plan.builder_line_items,
        merged_fl,
        plan.max_calls_per_month,
        plan.max_documents,
    )
    plan.max_calls_per_month = mc
    plan.max_documents = md
    db.commit()
    db.refresh(plan)
    log_admin_action(db, admin.id, admin.email, "plan.update", "plan", str(plan_id),
                     changes, request.client.host if request.client else None)
    return _plan_dict(plan, db)


@router.delete("/{plan_id}")
def delete_plan(
    plan_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("plans")),
    db: Session = Depends(get_db),
):
    plan = db.query(Plan).filter(Plan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    slug = plan.slug
    db.query(PackagePromotion).filter(PackagePromotion.plan_id == plan_id).delete(synchronize_session=False)
    db.delete(plan)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "plan.delete", "plan", str(plan_id),
                     {"slug": slug}, request.client.host if request.client else None)
    return {"status": "ok"}
