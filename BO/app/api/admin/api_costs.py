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

logger = logging.getLogger(__name__)
router = APIRouter()

# Cost constants (USD estimates per unit)
OPENAI_COST_PER_1K_TOKENS = 0.015   # GPT-4o realtime average
TWILIO_COST_PER_MINUTE = 0.0085     # Twilio voice per minute (approx)
TWILIO_COST_PER_SMS = 0.0079
PINECONE_COST_PER_1K_VECTORS = 0.096  # monthly estimate spread over queries
OPENAI_STT_COST_PER_MINUTE = 0.006
OPENAI_TTS_COST_PER_1K_CHARS = 0.015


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

    # Twilio: sum of actual call costs + estimated from duration
    twilio_actual = db.query(func.sum(Call.cost)).filter(Call.created_at >= since).scalar() or 0.0
    total_duration_sec = db.query(func.sum(Call.duration)).filter(
        Call.created_at >= since, Call.status == "completed"
    ).scalar() or 0
    twilio_estimated = round(float(total_duration_sec) / 60 * TWILIO_COST_PER_MINUTE, 4)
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

    openai_llm_cost = round(float(total_tokens) / 1000 * OPENAI_COST_PER_1K_TOKENS, 4)
    openai_stt_cost = round(float(total_duration_sec) / 60 * OPENAI_STT_COST_PER_MINUTE, 4)
    openai_cost = openai_llm_cost + openai_stt_cost

    total_cost = round(twilio_cost + openai_cost, 4)

    return {
        "period": period,
        "since": since.isoformat(),
        "costs": {
            "twilio": {
                "total": round(twilio_cost, 4),
                "actual_reported": round(float(twilio_actual), 4),
                "estimated_from_duration": round(twilio_estimated, 4),
                "per_minute_rate": TWILIO_COST_PER_MINUTE,
            },
            "openai": {
                "total": round(openai_cost, 4),
                "llm_tokens": round(openai_llm_cost, 4),
                "stt_transcription": round(openai_stt_cost, 4),
                "per_1k_tokens_rate": OPENAI_COST_PER_1K_TOKENS,
                "stt_per_minute_rate": OPENAI_STT_COST_PER_MINUTE,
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

        twilio = float(actual_cost) if float(actual_cost) > 0 else round(float(duration_sec) / 60 * TWILIO_COST_PER_MINUTE, 4)
        openai = round(float(tokens) / 1000 * OPENAI_COST_PER_1K_TOKENS + float(duration_sec) / 60 * OPENAI_STT_COST_PER_MINUTE, 4)
        total = round(twilio + openai, 4)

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
        twilio = actual if actual > 0 else round(duration_sec / 60 * TWILIO_COST_PER_MINUTE, 4)
        stt = round(duration_sec / 60 * OPENAI_STT_COST_PER_MINUTE, 4)
        result.append({
            "date": r.day.isoformat() if r.day else "",
            "call_count": r.call_count,
            "duration_minutes": round(duration_sec / 60, 2),
            "twilio_cost": twilio,
            "openai_stt_cost": stt,
            "total_cost": round(twilio + stt, 4),
        })
    return result
