"""
Operational scale / backpressure observability (Part 1).
"""
from fastapi import APIRouter

from app.utils.live_call_capacity import get_scale_snapshot

router = APIRouter()


@router.get("/scale")
def scale_health():
    """
    Live-call capacity snapshot for monitoring and load balancers.
    Does not hit the database. Safe to poll frequently.
    """
    snap = get_scale_snapshot()
    try:
        from app.services.realtime_bridge import active_sessions

        snap["active_sessions_in_process"] = len(active_sessions)
    except Exception as e:
        snap["active_sessions_error"] = str(e)
    return snap
