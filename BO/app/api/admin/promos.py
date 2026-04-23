"""Admin promo codes CRUD."""
from typing import Optional, List
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.promo_code import PromoCode
from app.models.plan import Plan
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action

router = APIRouter()


def _normalize_month_ints(raw: Optional[List]) -> List[int]:
    if not raw:
        return []
    out: List[int] = []
    for x in raw:
        try:
            n = int(x)
            if n > 0:
                out.append(n)
        except (TypeError, ValueError):
            continue
    return sorted(set(out))


def _offered_months_set_for_plan(db: Session, plan: Plan) -> set:
    from app.api.billing import _billing_periods_offered_from_bpp

    bpp = getattr(plan, "billing_period_pricing", None) or {}
    if not isinstance(bpp, dict):
        bpp = {}
    return set(_billing_periods_offered_from_bpp(bpp, db))


class PromoCreate(BaseModel):
    name: Optional[str] = None
    code: str
    discount_type: str
    discount_value: float
    usage_limit: Optional[int] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    apply_all_packages: bool = True
    plan_id: Optional[UUID] = None
    apply_all_billing_periods: bool = True
    allowed_billing_period_months: Optional[List[int]] = None


class PromoUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    discount_type: Optional[str] = None
    discount_value: Optional[float] = None
    usage_limit: Optional[int] = None
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    is_active: Optional[bool] = None
    apply_all_packages: Optional[bool] = None
    plan_id: Optional[UUID] = None
    apply_all_billing_periods: Optional[bool] = None
    allowed_billing_period_months: Optional[List[int]] = None


def _validate_promo_scope_payload(
    db: Session,
    *,
    apply_all_packages: bool,
    plan_id: Optional[UUID],
    apply_all_billing_periods: bool,
    allowed_billing_period_months: Optional[List[int]],
) -> tuple[bool, Optional[UUID], bool, Optional[List[int]]]:
    """Normalize flags + list; raise HTTPException on invalid combinations."""
    months = _normalize_month_ints(allowed_billing_period_months)
    restricted_plan: Optional[Plan] = None
    if not apply_all_packages:
        if plan_id is None:
            raise HTTPException(status_code=400, detail="Select a package when the coupon is not for all packages.")
        restricted_plan = db.query(Plan).filter(Plan.id == plan_id).first()
        if not restricted_plan:
            raise HTTPException(status_code=400, detail="Selected package not found.")
    else:
        plan_id = None

    if not apply_all_billing_periods:
        if not months:
            raise HTTPException(
                status_code=400,
                detail="Select at least one billing period when the coupon is not for all billing periods.",
            )
        if restricted_plan:
            offered = _offered_months_set_for_plan(db, restricted_plan)
            bad = [m for m in months if m not in offered]
            if bad:
                raise HTTPException(
                    status_code=400,
                    detail=f"These billing lengths are not sold on this package: {', '.join(str(x) for x in bad)}.",
                )
    else:
        months = []

    return apply_all_packages, plan_id, apply_all_billing_periods, (months if not apply_all_billing_periods else None)


@router.get("")
def list_promos(
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    promos = db.query(PromoCode).order_by(PromoCode.created_at.desc()).all()
    plan_ids = {p.plan_id for p in promos if p.plan_id}
    plan_names: dict = {}
    if plan_ids:
        for pl in db.query(Plan).filter(Plan.id.in_(plan_ids)).all():
            plan_names[str(pl.id)] = pl.name
    return [
        {
            "id": str(p.id),
            "name": getattr(p, "name", None),
            "code": p.code,
            "discount_type": p.discount_type,
            "discount_value": p.discount_value,
            "usage_limit": p.usage_limit,
            "used_count": p.used_count,
            "valid_from": p.valid_from.isoformat() if p.valid_from else None,
            "valid_until": p.valid_until.isoformat() if p.valid_until else None,
            "is_active": p.is_active,
            "apply_all_packages": getattr(p, "apply_all_packages", True),
            "plan_id": str(p.plan_id) if getattr(p, "plan_id", None) else None,
            "restricted_plan_name": plan_names.get(str(p.plan_id)) if getattr(p, "plan_id", None) else None,
            "apply_all_billing_periods": getattr(p, "apply_all_billing_periods", True),
            "allowed_billing_period_months": getattr(p, "allowed_billing_period_months", None) or [],
        }
        for p in promos
    ]


@router.post("", status_code=201)
def create_promo(
    data: PromoCreate,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    code_upper = data.code.strip().upper()
    if db.query(PromoCode).filter(PromoCode.code == code_upper).first():
        raise HTTPException(status_code=400, detail=f"Promo code '{data.code}' already exists")
    nm = (data.name or "").strip() or None

    ap_all_pkg, pid, ap_all_bp, months_list = _validate_promo_scope_payload(
        db,
        apply_all_packages=data.apply_all_packages,
        plan_id=data.plan_id,
        apply_all_billing_periods=data.apply_all_billing_periods,
        allowed_billing_period_months=data.allowed_billing_period_months,
    )

    promo = PromoCode(
        name=nm,
        code=code_upper,
        discount_type=data.discount_type,
        discount_value=data.discount_value,
        usage_limit=data.usage_limit,
        valid_from=data.valid_from,
        valid_until=data.valid_until,
        is_active=True,
        apply_all_packages=ap_all_pkg,
        plan_id=pid,
        apply_all_billing_periods=ap_all_bp,
        allowed_billing_period_months=months_list,
    )
    db.add(promo)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "promo.create", "promo", str(promo.id),
                     {"code": promo.code}, request.client.host if request.client else None)
    return {"id": str(promo.id), "code": promo.code}


@router.put("/{promo_id}")
def update_promo(
    promo_id: UUID,
    data: PromoUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    promo = db.query(PromoCode).filter(PromoCode.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promo not found")
    changes = data.model_dump(exclude_unset=True)
    if "code" in changes and changes["code"] is not None:
        new_code = str(changes["code"]).strip().upper()
        if new_code != promo.code:
            if db.query(PromoCode).filter(PromoCode.code == new_code, PromoCode.id != promo_id).first():
                raise HTTPException(status_code=400, detail=f"Promo code '{new_code}' already exists")
        changes["code"] = new_code
    if "name" in changes and changes["name"] is not None:
        n = str(changes["name"]).strip()
        changes["name"] = n or None

    scope_keys = {"apply_all_packages", "plan_id", "apply_all_billing_periods", "allowed_billing_period_months"}
    if scope_keys & set(changes.keys()):
        apply_all_packages = bool(changes.get("apply_all_packages", promo.apply_all_packages))
        if apply_all_packages:
            plan_id = None
        else:
            plan_id = changes["plan_id"] if "plan_id" in changes else promo.plan_id
        apply_all_bp = changes.get("apply_all_billing_periods", promo.apply_all_billing_periods)
        months_in = changes.get("allowed_billing_period_months", promo.allowed_billing_period_months)
        ap_all_pkg, pid, ap_all_bp, months_list = _validate_promo_scope_payload(
            db,
            apply_all_packages=bool(apply_all_packages),
            plan_id=plan_id,
            apply_all_billing_periods=bool(apply_all_bp),
            allowed_billing_period_months=months_in if isinstance(months_in, list) else None,
        )
        changes["apply_all_packages"] = ap_all_pkg
        changes["plan_id"] = pid
        changes["apply_all_billing_periods"] = ap_all_bp
        changes["allowed_billing_period_months"] = months_list

    for k, v in changes.items():
        setattr(promo, k, v)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "promo.update", "promo", str(promo_id),
                     changes, request.client.host if request.client else None)
    return {"status": "ok"}


@router.delete("/{promo_id}")
def delete_promo(
    promo_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    promo = db.query(PromoCode).filter(PromoCode.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promo not found")
    db.delete(promo)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "promo.delete", "promo", str(promo_id),
                     {"code": promo.code}, request.client.host if request.client else None)
    return {"status": "ok"}
