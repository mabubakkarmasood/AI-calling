"""Admin API cost estimation - Twilio, OpenAI, Pinecone usage aggregation."""
import logging
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, Date, and_

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.call import Call
from app.models.tenant_usage import TenantUsage
from app.models.tenant import Tenant
from app.utils.admin_auth import require_permission
from app.utils.provider_pricing import load_provider_pricing, openai_wholesale_usd_per_minute

logger = logging.getLogger(__name__)
router = APIRouter()


def _cost_rates(db: Session):
    cfg = load_provider_pricing(db)
    twilio_out = cfg.twilio.outbound_usd_per_minute
    twilio_in = cfg.twilio.inbound_usd_per_minute
    openai_1k = cfg.openai.cost_per_1k_tokens
    openai_per_min = openai_wholesale_usd_per_minute(cfg.openai)
    el_per_min = (
        cfg.elevenlabs.wholesale_usd_per_minute()
        if cfg.elevenlabs.enabled_globally
        else 0.0
    )
    return twilio_out, twilio_in, openai_1k, openai_per_min, el_per_min, cfg.elevenlabs


def _period_filter(period: str):
    now = datetime.utcnow()
    if period == "day":
        return now - timedelta(days=1)
    if period == "week":
        return now - timedelta(weeks=1)
    if period == "month":
        return now - timedelta(days=30)
    if period == "year":
        return now - timedelta(days=365)
    return now - timedelta(days=30)


@router.get("/summary")
def cost_summary(
    period: str = Query("month", regex="^(day|week|month|year)$"),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    since = _period_filter(period)
    twilio_out, twilio_in, openai_1k, openai_per_min, el_per_min, el_cfg = _cost_rates(db)
    twilio_rate = (twilio_out + twilio_in) / 2.0

    # Twilio: sum of actual call costs + estimated from duration
    twilio_actual = db.query(func.sum(Call.cost)).filter(Call.created_at >= since).scalar() or 0.0
    total_duration_sec = db.query(func.sum(Call.duration)).filter(
        Call.created_at >= since, Call.status == "completed"
    ).scalar() or 0
    twilio_estimated = round(float(total_duration_sec) / 60 * twilio_rate, 4)
    twilio_cost = float(twilio_actual) if float(twilio_actual) > 0 else twilio_estimated

    # Call counts
    total_calls = db.query(func.count(Call.id)).filter(Call.created_at >= since).scalar() or 0
    inbound_calls = db.query(func.count(Call.id)).filter(Call.created_at >= since, Call.direction == "inbound").scalar() or 0
    outbound_calls = total_calls - inbound_calls

    # OpenAI: tokens from tenant_usage
    month_year = since.strftime("%Y-%m")
    total_tokens = 0
    if period in ("day", "week"):
        total_tokens = db.query(func.sum(TenantUsage.tokens_used)).filter(
            TenantUsage.month_year >= month_year
        ).scalar() or 0
    else:
        total_tokens = db.query(func.sum(TenantUsage.tokens_used)).scalar() or 0

    openai_llm_cost = round(float(total_tokens) / 1000 * openai_1k, 4)
    openai_stt_cost = round(float(total_duration_sec) / 60 * openai_per_min, 4)
    openai_cost = openai_llm_cost + openai_stt_cost
    duration_min = float(total_duration_sec) / 60
    elevenlabs_tts_cost = round(duration_min * el_per_min, 4) if el_per_min > 0 else 0.0

    total_cost = round(twilio_cost + openai_cost + elevenlabs_tts_cost, 4)

    return {
        "period": period,
        "since": since.isoformat(),
        "costs": {
            "twilio": {
                "total": round(twilio_cost, 4),
                "actual_reported": round(float(twilio_actual), 4),
                "estimated_from_duration": round(twilio_estimated, 4),
                "per_minute_rate": twilio_rate,
                "outbound_per_minute_rate": twilio_out,
                "inbound_per_minute_rate": twilio_in,
            },
            "openai": {
                "total": round(openai_cost, 4),
                "llm_tokens": round(openai_llm_cost, 4),
                "stt_transcription": round(openai_stt_cost, 4),
                "per_1k_tokens_rate": openai_1k,
                "stt_per_minute_rate": openai_per_min,
            },
            "elevenlabs": {
                "total": round(elevenlabs_tts_cost, 4),
                "tts_voice": round(elevenlabs_tts_cost, 4),
                "per_minute_rate": el_per_min,
                "per_1k_characters_rate": el_cfg.usd_per_1k_characters,
                "estimated_characters_per_minute": el_cfg.estimated_characters_per_minute,
                "enabled_globally": el_cfg.enabled_globally,
            },
            "total": total_cost,
        },
        "usage": {
            "total_calls": total_calls,
            "inbound_calls": inbound_calls,
            "outbound_calls": outbound_calls,
            "total_duration_minutes": round(float(total_duration_sec) / 60, 2),
            "total_tokens": int(total_tokens),
        },
    }


@router.get("/by-tenant")
def cost_by_tenant(
    period: str = Query("month", regex="^(day|week|month|year)$"),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    since = _period_filter(period)
    month_year = since.strftime("%Y-%m")
    twilio_out, _, openai_1k, openai_per_min, el_per_min, _ = _cost_rates(db)

    tenants = db.query(Tenant).filter(Tenant.is_active == True).all()
    result = []
    for t in tenants:
        call_count = db.query(func.count(Call.id)).filter(
            Call.tenant_id == t.id, Call.created_at >= since
        ).scalar() or 0
        duration_sec = db.query(func.sum(Call.duration)).filter(
            Call.tenant_id == t.id, Call.created_at >= since, Call.status == "completed"
        ).scalar() or 0
        actual_cost = db.query(func.sum(Call.cost)).filter(
            Call.tenant_id == t.id, Call.created_at >= since
        ).scalar() or 0.0

        usage = db.query(TenantUsage).filter(
            TenantUsage.tenant_id == t.id, TenantUsage.month_year >= month_year
        ).first()
        tokens = usage.tokens_used if usage else 0

        twilio = float(actual_cost) if float(actual_cost) > 0 else round(float(duration_sec) / 60 * twilio_out, 4)
        dur_min = float(duration_sec) / 60
        openai = round(float(tokens) / 1000 * openai_1k + dur_min * openai_per_min, 4)
        elevenlabs = round(dur_min * el_per_min, 4) if el_per_min > 0 else 0.0
        total = round(twilio + openai + elevenlabs, 4)

        if call_count == 0 and tokens == 0:
            continue
        result.append({
            "tenant_id": str(t.id),
            "tenant_name": t.name,
            "subscription_plan": t.subscription_plan,
            "call_count": call_count,
            "duration_minutes": round(float(duration_sec) / 60, 2),
            "tokens_used": tokens,
            "twilio_cost": twilio,
            "openai_cost": openai,
            "elevenlabs_cost": elevenlabs,
            "total_cost": total,
        })
    result.sort(key=lambda x: x["total_cost"], reverse=True)
    return result


@router.get("/daily")
def cost_daily(
    days: int = Query(30, ge=1, le=365),
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    since = datetime.utcnow() - timedelta(days=days)
    twilio_out, _, _, openai_per_min, el_per_min, _ = _cost_rates(db)
    rows = db.query(
        cast(Call.created_at, Date).label("day"),
        func.count(Call.id).label("call_count"),
        func.sum(Call.duration).label("duration_sec"),
        func.sum(Call.cost).label("actual_cost"),
    ).filter(Call.created_at >= since).group_by("day").order_by("day").all()

    result = []
    for r in rows:
        duration_sec = float(r.duration_sec or 0)
        actual = float(r.actual_cost or 0)
        twilio = actual if actual > 0 else round(duration_sec / 60 * twilio_out, 4)
        stt = round(duration_sec / 60 * openai_per_min, 4)
        el = round(duration_sec / 60 * el_per_min, 4) if el_per_min > 0 else 0.0
        result.append({
            "date": r.day.isoformat() if r.day else "",
            "call_count": r.call_count,
            "duration_minutes": round(duration_sec / 60, 2),
            "twilio_cost": twilio,
            "openai_stt_cost": stt,
            "elevenlabs_tts_cost": el,
            "total_cost": round(twilio + stt + el, 4),
        })
    return result
