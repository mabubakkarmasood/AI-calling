from time import time
from typing import Optional, List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.call import Call
from app.models.lead import Lead
from app.schemas.call import CallResponse, CallListResponse, CallInitiate
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()

ACTIVE_CALL_STATUSES = ("initiated", "ringing", "in_progress")

# Cache Twilio sync: only hit Twilio API every 10s per call (avoids excessive API calls)
_twilio_sync_cache: dict[str, float] = {}
_TWILIO_SYNC_CACHE_TTL = 10


@router.get("", response_model=CallListResponse)
def list_calls(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status_filter: Optional[str] = Query(None, alias="status"),
    direction: Optional[str] = Query(None),
    campaign_id: Optional[UUID] = None,
    lead_id: Optional[UUID] = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List all calls for the current tenant."""
    query = db.query(Call).filter(Call.tenant_id == tenant_id)

    if status_filter:
        query = query.filter(Call.status == status_filter)
    if direction:
        query = query.filter(Call.direction == direction)
    if campaign_id:
        query = query.filter(Call.campaign_id == campaign_id)
    if lead_id:
        query = query.filter(Call.lead_id == lead_id)

    total = query.count()
    calls = query.order_by(Call.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    return CallListResponse(
        calls=[CallResponse.model_validate(c) for c in calls],
        total=total,
        page=page,
        page_size=page_size,
    )


def _sync_call_status_with_twilio(call: Call, db: Session) -> bool:
    """
    If call has Twilio SID and we think it's active, check Twilio.
    If Twilio says it ended, update our DB and return True (call is no longer active).
    """
    if not call.vapi_call_id:
        return False
    cid = str(call.id)
    now = time()
    if cid in _twilio_sync_cache and (now - _twilio_sync_cache[cid]) < _TWILIO_SYNC_CACHE_TTL:
        return False  # Skip; recently synced
    try:
        from app.models.tenant import Tenant
        from app.services.calling_service import CallingService
        tenant = db.query(Tenant).filter(Tenant.id == call.tenant_id).first()
        if not tenant:
            return False
        svc = CallingService()
        twilio = svc._client_for_tenant(tenant)
        twilio_call = twilio.calls(call.vapi_call_id).fetch()
        twilio_status = (twilio_call.status or "").lower()
        # Map Twilio terminal statuses to ours
        if twilio_status in ("completed", "busy", "no-answer", "failed", "canceled"):
            from datetime import datetime
            call.status = "completed" if twilio_status == "completed" else (
                "no_answer" if twilio_status in ("busy", "no-answer") else "failed"
            )
            call.ended_at = datetime.utcnow()
            if twilio_call.duration:
                call.duration = int(twilio_call.duration)
            db.commit()
            _twilio_sync_cache.pop(cid, None)
            return True
    except Exception:
        pass
    _twilio_sync_cache[cid] = now
    return False


@router.get("/active", response_model=List[dict])
def list_active_calls(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List calls that are currently active (initiated, ringing, or in progress)."""
    calls = (
        db.query(Call)
        .options(joinedload(Call.lead))
        .filter(Call.tenant_id == tenant_id)
        .filter(Call.status.in_(ACTIVE_CALL_STATUSES))
        .order_by(Call.created_at.desc())
        .all()
    )
    # Sync with Twilio: if call ended remotely, update DB and exclude from active
    still_active = []
    for c in calls:
        if _sync_call_status_with_twilio(c, db):
            continue  # Call was ended in Twilio, exclude
        still_active.append(c)
    calls = still_active

    def _utc_iso(dt):
        """Return ISO string with Z suffix so frontend interprets as UTC."""
        if dt is None:
            return None
        s = dt.isoformat()
        return s + "Z" if not s.endswith("Z") and "+" not in s else s

    return [
        {
            "id": str(c.id),
            "status": c.status,
            "vapi_call_id": c.vapi_call_id,
            "started_at": _utc_iso(c.started_at),
            "created_at": _utc_iso(c.created_at),
            "lead_id": str(c.lead_id) if c.lead_id else None,
            "lead_name": c.lead.name if c.lead else "Unknown",
            "lead_phone": c.lead.phone if c.lead else "",
        }
        for c in calls
    ]


@router.post("/{call_id}/end", response_model=CallResponse)
def end_call(
    call_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """End an active call. Hangs up via Twilio."""
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if call.status not in ACTIVE_CALL_STATUSES:
        raise HTTPException(status_code=400, detail=f"Call is not active (status: {call.status})")
    if not call.vapi_call_id:
        raise HTTPException(status_code=400, detail="No Twilio call ID - cannot hang up")

    from app.services.calling_service import CallingService
    from app.models.tenant import Tenant
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    try:
        svc = CallingService()
        svc.end_call(call.vapi_call_id, tenant)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to end call: {str(e)}")

    call.status = "completed"
    from datetime import datetime
    call.ended_at = datetime.utcnow()
    if call.started_at:
        call.duration = int((call.ended_at - call.started_at).total_seconds())
    db.commit()
    db.refresh(call)
    return CallResponse.model_validate(call)


@router.post("/initiate", response_model=CallResponse, status_code=status.HTTP_201_CREATED)
async def initiate_call(
    call_data: CallInitiate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Manually initiate a call to a lead."""
    # Check call limit before initiating
    from app.services.usage_service import UsageService
    usage_service = UsageService(db)
    allowed, error_msg, current, limit = usage_service.check_call_limit(tenant_id)
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": error_msg,
                "current_usage": current,
                "limit": limit,
                "upgrade_url": "/billing",
            },
        )

    lead = db.query(Lead).filter(Lead.id == call_data.lead_id, Lead.tenant_id == tenant_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    call = Call(
        tenant_id=tenant_id,
        lead_id=lead.id,
        campaign_id=call_data.campaign_id,
        call_type=call_data.call_type,
        status="initiated",
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    # Trigger the actual call via Twilio
    from app.services.calling_service import CallingService
    from app.utils.live_call_capacity import LiveCallCapacityExceeded
    try:
        svc = CallingService()
        twilio_call = await svc.create_outbound_call(
            tenant_id=str(tenant_id),
            lead_phone=lead.phone,
            lead_name=lead.name,
            call_id=str(call.id),
            db=db,
        )
        call.vapi_call_id = twilio_call.get("id")  # Stores Twilio SID
        call.status = "ringing"
        db.commit()
        db.refresh(call)
    except LiveCallCapacityExceeded as e:
        call.status = "failed"
        db.commit()
        db.refresh(call)
        raise HTTPException(status_code=503, detail=e.message)
    except Exception as e:
        call.status = "failed"
        db.commit()
        db.refresh(call)
        raise HTTPException(status_code=500, detail=f"Failed to initiate call: {str(e)}")

    return CallResponse.model_validate(call)


@router.get("/ai-notes", response_model=dict)
def list_ai_notes(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    search: Optional[str] = Query(None),
    sentiment: Optional[str] = Query(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List calls that have AI notes, with lead info attached."""
    from sqlalchemy import func, cast
    from sqlalchemy.dialects.postgresql import JSONB

    query = (
        db.query(Call)
        .options(joinedload(Call.lead))
        .filter(Call.tenant_id == tenant_id, Call.ai_notes.isnot(None))
    )

    if sentiment:
        query = query.filter(Call.ai_notes["sentiment"].astext == sentiment)

    total = query.count()
    calls = query.order_by(Call.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

    # Aggregate stats across all calls with notes
    all_notes_calls = db.query(Call).filter(Call.tenant_id == tenant_id, Call.ai_notes.isnot(None)).all()
    sentiments = {}
    total_pain_points = 0
    total_action_items = 0
    total_buying_signals = 0
    total_objections = 0
    total_meetings = 0
    for c in all_notes_calls:
        n = c.ai_notes or {}
        s = n.get("sentiment", "unknown")
        sentiments[s] = sentiments.get(s, 0) + 1
        total_pain_points += len(n.get("lead_pain_points") or [])
        total_action_items += len(n.get("action_items") or [])
        total_buying_signals += len(n.get("buying_signals") or [])
        total_objections += len(n.get("objections_raised") or [])
        if c.meeting_time:
            total_meetings += 1

    results = []
    for c in calls:
        results.append({
            "id": str(c.id),
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "duration": c.duration,
            "status": c.status,
            "interest_level": c.interest_level,
            "meeting_time": c.meeting_time.isoformat() if c.meeting_time else None,
            "summary": c.summary,
            "ai_notes": c.ai_notes,
            "lead_name": c.lead.name if c.lead else "Unknown",
            "lead_company": c.lead.company if c.lead else None,
            "lead_email": c.lead.email if c.lead else None,
            "lead_phone": c.lead.phone if c.lead else None,
            "lead_id": str(c.lead_id) if c.lead_id else None,
        })

    return {
        "notes": results,
        "total": total,
        "page": page,
        "page_size": page_size,
        "stats": {
            "total_notes": len(all_notes_calls),
            "sentiments": sentiments,
            "total_pain_points": total_pain_points,
            "total_action_items": total_action_items,
            "total_buying_signals": total_buying_signals,
            "total_objections": total_objections,
            "total_meetings": total_meetings,
        },
    }


@router.get("/stats/summary", response_model=dict)
def get_call_stats(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get call statistics for the dashboard."""
    from sqlalchemy import func

    total = db.query(func.count(Call.id)).filter(Call.tenant_id == tenant_id).scalar()
    completed = db.query(func.count(Call.id)).filter(
        Call.tenant_id == tenant_id, Call.status == "completed"
    ).scalar()
    meetings = db.query(func.count(Call.id)).filter(
        Call.tenant_id == tenant_id, Call.meeting_time.isnot(None)
    ).scalar()
    avg_duration = db.query(func.avg(Call.duration)).filter(
        Call.tenant_id == tenant_id, Call.duration.isnot(None)
    ).scalar()

    by_status = (
        db.query(Call.status, func.count(Call.id))
        .filter(Call.tenant_id == tenant_id)
        .group_by(Call.status)
        .all()
    )
    by_interest = (
        db.query(Call.interest_level, func.count(Call.id))
        .filter(Call.tenant_id == tenant_id, Call.interest_level.isnot(None))
        .group_by(Call.interest_level)
        .all()
    )

    return {
        "total_calls": total,
        "completed_calls": completed,
        "meetings_booked": meetings,
        "avg_duration_seconds": round(float(avg_duration or 0), 1),
        "by_status": {s: c for s, c in by_status},
        "by_interest": {i: c for i, c in by_interest},
    }


@router.post("/backfill-notes", response_model=dict)
def backfill_ai_notes(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Generate AI notes for all existing calls that have transcripts but no notes."""
    import json as _json
    from openai import OpenAI
    from app.config import get_settings
    settings = get_settings()

    calls = (
        db.query(Call)
        .filter(
            Call.tenant_id == tenant_id,
            Call.transcript.isnot(None),
            Call.transcript != "",
            Call.ai_notes.is_(None),
        )
        .all()
    )

    if not calls:
        return {"message": "No calls need backfilling", "processed": 0, "failed": 0}

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    processed = 0
    failed = 0

    for call in calls:
        try:
            notes_response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": """Analyze this sales call transcript and return a JSON object with these fields:
{
  "key_discussion_points": ["point 1", "point 2", ...],
  "lead_pain_points": ["pain point 1", ...],
  "objections_raised": ["objection 1", ...],
  "buying_signals": ["signal 1", ...],
  "competitor_mentions": ["competitor or alternative mentioned", ...],
  "action_items": ["follow up on X", "send Y", ...],
  "sentiment": "positive" | "neutral" | "negative" | "mixed",
  "sentiment_shifts": ["Started hesitant but warmed up after pricing discussion", ...],
  "budget_indicators": "any budget/pricing info mentioned or null",
  "decision_timeline": "any timeline info or null",
  "decision_makers": ["names/roles of decision makers mentioned", ...],
  "recommended_next_steps": ["step 1", "step 2", ...],
  "meeting_prep_notes": "What the sales rep should know/prepare for the follow-up meeting"
}
Return ONLY valid JSON. For empty arrays use []. For null strings use null. Be specific and actionable.""",
                    },
                    {"role": "user", "content": call.transcript},
                ],
                max_tokens=800,
                response_format={"type": "json_object"},
            )
            call.ai_notes = _json.loads(notes_response.choices[0].message.content)
            db.commit()
            processed += 1
        except Exception:
            failed += 1

    return {"message": "Backfill complete", "processed": processed, "failed": failed}


@router.get("/{call_id}", response_model=CallResponse)
def get_call(
    call_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get a single call by ID."""
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    return CallResponse.model_validate(call)
