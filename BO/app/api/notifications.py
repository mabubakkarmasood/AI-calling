"""
Notifications API - returns recent activity for the user.
"""
from datetime import datetime, timedelta
from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.database import get_db
from app.models.call import Call
from app.models.campaign import Campaign
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()


def _iso_utc(dt: datetime | None) -> str:
    """Serialize naive UTC DB timestamps with Z so browsers parse correctly."""
    if dt is None:
        dt = datetime.utcnow()
    s = dt.isoformat()
    if s.endswith("Z"):
        return s
    if "+" in s[10:] or "-" in s[10:]:
        return s
    return f"{s}Z"


@router.get("")
def get_notifications(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
    limit: int = 20,
):
    """Get recent notifications (calls, campaigns) for the tenant."""
    notifications = []
    since = datetime.utcnow() - timedelta(days=7)

    # Recent completed calls
    from sqlalchemy.orm import joinedload
    calls = (
        db.query(Call)
        .options(joinedload(Call.lead))
        .filter(
            Call.tenant_id == tenant_id,
            Call.created_at >= since,
            Call.status.in_(["completed", "failed", "no_answer"]),
        )
        .order_by(desc(Call.created_at))
        .limit(limit)
        .all()
    )
    for c in calls:
        lead_name = c.lead.name if c.lead else "Unknown"
        if c.status == "completed":
            notifications.append({
                "id": str(c.id),
                "type": "call_completed",
                "title": "Call completed",
                "message": f"Call with {lead_name} completed",
                "created_at": _iso_utc(c.ended_at or c.started_at or c.created_at),
                "link": "/calls",
            })
        elif c.status == "failed":
            notifications.append({
                "id": str(c.id),
                "type": "call_failed",
                "title": "Call failed",
                "message": f"Call to {lead_name} did not connect",
                "created_at": _iso_utc(c.ended_at or c.started_at or c.created_at),
                "link": "/calls",
            })
        elif c.status == "no_answer":
            notifications.append({
                "id": str(c.id),
                "type": "call_no_answer",
                "title": "No answer",
                "message": f"{lead_name} did not answer",
                "created_at": _iso_utc(c.ended_at or c.started_at or c.created_at),
                "link": "/calls",
            })

    # Recent campaign status changes
    campaigns = (
        db.query(Campaign)
        .filter(
            Campaign.tenant_id == tenant_id,
            Campaign.updated_at >= since,
        )
        .order_by(desc(Campaign.updated_at))
        .limit(5)
        .all()
    )
    for camp in campaigns:
        if camp.status == "active":
            notifications.append({
                "id": f"camp-{camp.id}",
                "type": "campaign_started",
                "title": "Campaign running",
                "message": f"{camp.name} is making calls",
                "created_at": _iso_utc(camp.started_at or camp.updated_at),
                "link": "/campaigns",
            })

    # Sort by created_at descending
    notifications.sort(key=lambda x: x["created_at"], reverse=True)
    return {"notifications": notifications[:limit], "unread_count": len(notifications[:limit])}
