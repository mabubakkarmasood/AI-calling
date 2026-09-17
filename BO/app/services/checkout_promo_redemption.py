"""Idempotent promo / coupon redemption counting for Stripe Checkout (verify + webhook)."""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.checkout_promo_consumption import CheckoutPromoConsumption
from app.models.package_promotion import PackagePromotion
from app.models.promo_code import PromoCode
from app.utils.package_promotions import infer_promotion_id_from_checkout_metadata

logger = logging.getLogger(__name__)


def consume_from_checkout_metadata(
    db: Session,
    checkout_session_id: Optional[str],
    metadata: Optional[Dict[str, Any]],
) -> None:
    """Resolve promotion/coupon ids from Stripe session metadata, then count usage once."""
    meta = metadata if isinstance(metadata, dict) else {}
    cid = (meta.get("coupon_id") or "").strip()
    pid = infer_promotion_id_from_checkout_metadata(db, meta) or ""
    consume_promo_redemptions_if_first_for_session(
        db,
        checkout_session_id,
        pid or None,
        cid or None,
    )


def consume_promo_redemptions_if_first_for_session(
    db: Session,
    checkout_session_id: Optional[str],
    promotion_id_str: Optional[str],
    coupon_id_str: Optional[str],
) -> None:
    """
    Increment package_promotion.used_count (redemptions_used) and/or promo_codes.used_count
    once per Stripe Checkout Session id.

    Safe to call from both POST /billing/verify-checkout-session and Stripe
    checkout.session.completed - only the first successful insert for ``cs_...`` wins.
    """
    sid = (checkout_session_id or "").strip()
    if not sid.startswith("cs_"):
        return
    pid = (promotion_id_str or "").strip()
    cid = (coupon_id_str or "").strip()
    if not pid and not cid:
        return

    pr: Optional[PackagePromotion] = None
    pc: Optional[PromoCode] = None

    if pid:
        try:
            uid = UUID(pid)
        except (ValueError, TypeError, AttributeError):
            uid = None
        if uid is not None:
            pr = (
                db.query(PackagePromotion)
                .filter(PackagePromotion.id == uid)
                .with_for_update()
                .first()
            )
            if pr:
                cap = pr.max_redemptions
                if cap is not None and (pr.redemptions_used or 0) >= cap:
                    logger.warning(
                        "checkout promo: promotion %s already at max_redemptions=%s (session %s)",
                        uid,
                        cap,
                        sid[:40],
                    )
                    return

    if cid:
        try:
            cuid = UUID(cid)
        except (ValueError, TypeError, AttributeError):
            cuid = None
        if cuid is not None:
            pc = (
                db.query(PromoCode)
                .filter(PromoCode.id == cuid)
                .with_for_update()
                .first()
            )
            if pc:
                lim = pc.usage_limit
                if lim is not None and (pc.used_count or 0) >= lim:
                    logger.warning(
                        "checkout promo: coupon %s already at usage_limit=%s (session %s)",
                        cuid,
                        lim,
                        sid[:40],
                    )
                    return

    if not pr and not pc:
        logger.warning(
            "checkout promo: session %s had promo/coupon ids but no matching rows (promotion=%s coupon=%s)",
            sid[:40],
            pid[:36] if pid else "",
            cid[:36] if cid else "",
        )
        return

    try:
        with db.begin_nested():
            db.add(CheckoutPromoConsumption(checkout_session_id=sid[:255]))
            db.flush()
    except IntegrityError:
        # Another request (verify vs webhook, or Stripe retry) already counted this session.
        return

    if pr:
        pr.redemptions_used = (pr.redemptions_used or 0) + 1
        if pr.max_redemptions is not None and pr.redemptions_used >= pr.max_redemptions:
            pr.is_active = False
    if pc:
        pc.used_count = (pc.used_count or 0) + 1
        if pc.usage_limit is not None and pc.used_count >= pc.usage_limit:
            pc.is_active = False
