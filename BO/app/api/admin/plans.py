"""Admin plans CRUD."""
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
from app.utils.package_promotions import load_promotions_by_plan_ids, promotion_to_dict, utc_now_naive

router = APIRouter()


class PlanCreate(BaseModel):
    slug: str
    name: str
    price_monthly: float = 0
    price_annually: Optional[float] = None
    billing_period_months: int = 1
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
    max_calls_per_month: Optional[int] = None
    max_documents: Optional[int] = None
    features: Optional[List[str]] = None
    feature_limits: Optional[Dict[str, Any]] = None
    builder_line_items: Optional[List[Dict[str, Any]]] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


def _plan_dict(p: Plan) -> dict:
    return enrich_plan_dict(
        {
            "id": str(p.id),
            "slug": p.slug,
            "name": p.name,
            "price_monthly": p.price_monthly,
            "price_annually": p.price_annually,
            "billing_period_months": getattr(p, "billing_period_months", None) or 1,
            "max_calls_per_month": p.max_calls_per_month,
            "max_documents": p.max_documents,
            "features": p.features or [],
            "feature_limits": p.feature_limits or {},
            "builder_line_items": p.builder_line_items or [],
            "is_active": p.is_active,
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
        d = _plan_dict(p)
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
    if db.query(Plan).filter(Plan.slug == data.slug).first():
        raise HTTPException(status_code=400, detail=f"Plan slug '{data.slug}' already exists")
    merged_fl = merge_feature_limits_from_builder(data.builder_line_items, data.feature_limits)
    mc, md = persist_legacy_limits(
        data.builder_line_items,
        merged_fl,
        data.max_calls_per_month,
        data.max_documents,
    )
    bpm = data.billing_period_months if data.billing_period_months in (1, 3, 6, 9, 12) else 1
    plan = Plan(
        slug=data.slug,
        name=data.name,
        price_monthly=data.price_monthly,
        price_annually=data.price_annually,
        billing_period_months=bpm,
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
                     {"slug": data.slug}, request.client.host if request.client else None)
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
        if bpm not in (1, 3, 6, 9, 12):
            raise HTTPException(status_code=400, detail="billing_period_months must be 1, 3, 6, 9, or 12")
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
    log_admin_action(db, admin.id, admin.email, "plan.update", "plan", str(plan_id),
                     changes, request.client.host if request.client else None)
    return {"status": "ok"}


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
