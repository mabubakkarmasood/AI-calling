"""Admin CRUD for package-level promotions (marketing windows per plan)."""
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.plan import Plan
from app.models.package_promotion import PackagePromotion
from app.utils.admin_auth import require_permission
from app.utils.audit import log_admin_action
from app.utils.package_promotions import (
    promotion_to_dict,
    utc_now_naive,
    compute_effective_prices,
    compute_promo_period_sale_prices,
)
from app.utils.billing_period_price import compute_period_prices_snapshot
from app.utils.billing_periods import get_snapshot_months_tuple

router = APIRouter()


class PackagePromotionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    description: Optional[str] = None
    plan_id: UUID
    starts_at: datetime
    ends_at: datetime
    is_active: bool = True
    # % off the package list price (0-100). Example: list $100, 50% -> sale $50.
    discount_mode: Optional[str] = None  # "percent" | "amount"
    discount_amount_monthly: Optional[float] = Field(None, ge=0)
    discount_amount_annually: Optional[float] = Field(None, ge=0)
    discount_percent_monthly: Optional[float] = Field(None, ge=0, le=100)
    discount_percent_annually: Optional[float] = Field(None, ge=0, le=100)
    # Legacy fixed sale amounts (ignored if discount % is set for that period).
    promo_price_monthly: Optional[float] = None
    promo_price_annually: Optional[float] = None
    max_redemptions: Optional[int] = Field(None, ge=1)
    # Keys "1","3","9","12" -> {"mode":"percent"|"amount","value":float}. Overrides flat discount_* when set.
    period_discounts: Optional[Dict[str, Any]] = None


class PackagePromotionUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    description: Optional[str] = None
    plan_id: Optional[UUID] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    is_active: Optional[bool] = None
    discount_mode: Optional[str] = None
    discount_amount_monthly: Optional[float] = Field(None, ge=0)
    discount_amount_annually: Optional[float] = Field(None, ge=0)
    discount_percent_monthly: Optional[float] = Field(None, ge=0, le=100)
    discount_percent_annually: Optional[float] = Field(None, ge=0, le=100)
    promo_price_monthly: Optional[float] = None
    promo_price_annually: Optional[float] = None
    max_redemptions: Optional[int] = Field(None, ge=1)
    period_discounts: Optional[Dict[str, Any]] = None


@router.get("")
def list_package_promotions(
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    rows = db.query(PackagePromotion).order_by(PackagePromotion.created_at.desc()).all()
    plan_map = {str(p.id): p for p in db.query(Plan).all()}
    now = utc_now_naive()
    vm = get_snapshot_months_tuple(db)
    out = []
    for r in rows:
        pd = promotion_to_dict(r, now)
        pl = plan_map.get(str(r.plan_id))
        if pl:
            bpp = getattr(pl, "billing_period_pricing", None) or {}
            if not isinstance(bpp, dict):
                bpp = {}
            eff_m, eff_a = compute_effective_prices(
                r,
                float(pl.price_monthly),
                float(pl.price_annually) if pl.price_annually is not None else None,
            )
            if getattr(r, "period_discounts", None):
                pp_sale = compute_promo_period_sale_prices(r, float(pl.price_monthly), bpp, vm)
                eff_m = float(pp_sale.get("1", eff_m))
            pd["computed_sale_monthly"], pd["computed_sale_annually"] = eff_m, eff_a
            pd["plan_list_price_monthly"] = float(pl.price_monthly)
            pd["plan_list_price_annually"] = float(pl.price_annually) if pl.price_annually is not None else None
            pd["plan_period_prices"] = compute_period_prices_snapshot(float(pl.price_monthly), bpp, vm)
            pd["promo_period_prices"] = compute_promo_period_sale_prices(r, float(pl.price_monthly), bpp, vm)
        else:
            pd["computed_sale_monthly"] = None
            pd["computed_sale_annually"] = None
            pd["plan_list_price_monthly"] = None
            pd["plan_list_price_annually"] = None
            pd["plan_period_prices"] = None
            pd["promo_period_prices"] = None
        out.append(
            {
                **pd,
                "plan_slug": pl.slug if pl else None,
                "plan_name": pl.name if pl else None,
            }
        )
    return out


@router.post("", status_code=201)
def create_package_promotion(
    data: PackagePromotionCreate,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    if not db.query(Plan).filter(Plan.id == data.plan_id).first():
        raise HTTPException(status_code=400, detail="Plan not found")
    if data.ends_at <= data.starts_at:
        raise HTTPException(status_code=400, detail="ends_at must be after starts_at")
    row = PackagePromotion(
        name=data.name.strip(),
        description=(data.description or "").strip() or None,
        plan_id=data.plan_id,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        is_active=data.is_active,
        discount_mode=(data.discount_mode or "").strip() or None,
        discount_amount_monthly=data.discount_amount_monthly,
        discount_amount_annually=data.discount_amount_annually,
        discount_percent_monthly=data.discount_percent_monthly,
        discount_percent_annually=data.discount_percent_annually,
        promo_price_monthly=data.promo_price_monthly,
        promo_price_annually=data.promo_price_annually,
        max_redemptions=data.max_redemptions,
        redemptions_used=0,
        period_discounts=data.period_discounts,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "package_promotion.create",
        "package_promotion",
        str(row.id),
        {"name": row.name, "plan_id": str(row.plan_id)},
        request.client.host if request.client else None,
    )
    return {"id": str(row.id)}


@router.put("/{promo_id}")
def update_package_promotion(
    promo_id: UUID,
    data: PackagePromotionUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    row = db.query(PackagePromotion).filter(PackagePromotion.id == promo_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Promotion not found")
    changes = data.model_dump(exclude_unset=True)
    if "plan_id" in changes and changes["plan_id"]:
        if not db.query(Plan).filter(Plan.id == changes["plan_id"]).first():
            raise HTTPException(status_code=400, detail="Plan not found")
    for k, v in changes.items():
        setattr(row, k, v)
    if row.ends_at <= row.starts_at:
        raise HTTPException(status_code=400, detail="ends_at must be after starts_at")
    db.commit()
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "package_promotion.update",
        "package_promotion",
        str(promo_id),
        changes,
        request.client.host if request.client else None,
    )
    return {"status": "ok"}


@router.delete("/{promo_id}")
def delete_package_promotion(
    promo_id: UUID,
    request: Request,
    admin: AdminUser = Depends(require_permission("promos")),
    db: Session = Depends(get_db),
):
    row = db.query(PackagePromotion).filter(PackagePromotion.id == promo_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Promotion not found")
    db.delete(row)
    db.commit()
    log_admin_action(
        db,
        admin.id,
        admin.email,
        "package_promotion.delete",
        "package_promotion",
        str(promo_id),
        {},
        request.client.host if request.client else None,
    )
    return {"status": "ok"}
