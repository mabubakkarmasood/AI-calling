"""Reconcile stale or orphaned active call rows with Twilio and business rules."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from time import time
from typing import Optional

from sqlalchemy.orm import Session

from app.models.call import Call
from app.utils.voice_billing_rules import (
    DEFAULT_BILLING_BLOCK_SEC,
    DEFAULT_MIN_BILLABLE_SEC,
    VoiceBillingRules,
)

logger = logging.getLogger(__name__)

ACTIVE_CALL_STATUSES = ("initiated", "ringing", "in_progress")

# Terminal statuses where Twilio duration is often ring/no-connect time, not talk time.
_UNANSWERED_TERMINAL_STATUSES = frozenset({"no_answer", "busy", "failed"})

TWILIO_MIN_BILLABLE_SEC = DEFAULT_MIN_BILLABLE_SEC
TWILIO_BILLING_BLOCK_SEC = DEFAULT_BILLING_BLOCK_SEC
_TERMINAL_STATUSES = frozenset({"completed", "no_answer", "busy", "failed", "voicemail"})
_MIN_CHARGE_STATUSES = frozenset({"no_answer", "busy", "failed", "voicemail"})

_twilio_sync_cache: dict[str, float] = {}
TWILIO_SYNC_CACHE_TTL_SEC = 3
STALE_ACTIVE_CALL_MINUTES = 45


def compute_twilio_billable_duration_seconds(
    status: str,
    twilio_duration_sec: Optional[int],
    *,
    had_connection: bool = False,
    rules: Optional[VoiceBillingRules] = None,
) -> int:
    """
    Seconds charged on per_minute packages - uses admin module rules (min + block size).
    """
    cfg = rules or VoiceBillingRules()
    min_sec = max(1, int(cfg.min_billable_sec))
    block = max(1, int(cfg.billing_block_sec))
    if status not in _TERMINAL_STATUSES:
        return 0
    raw = max(0, int(twilio_duration_sec or 0))
    if status in _MIN_CHARGE_STATUSES:
        raw = max(raw, min_sec)
    elif status == "completed" and not had_connection:
        raw = max(raw, min_sec)
    if raw <= 0:
        return 0
    return ((raw + block - 1) // block) * block


def resolve_billable_duration_seconds(
    call: Call,
    twilio_duration_sec: Optional[int] = None,
) -> int:
    """
    Talk time only - not ring time. Unanswered / failed calls return 0 even if Twilio reports seconds.
    """
    if call.status in _UNANSWERED_TERMINAL_STATUSES:
        return 0
    if call.status == "voicemail":
        return 0
    if call.status == "completed" and not call.started_at:
        return 0
    if call.started_at and call.ended_at:
        return max(0, int((call.ended_at - call.started_at).total_seconds()))
    if call.started_at and twilio_duration_sec is not None:
        return max(0, int(twilio_duration_sec))
    return 0


def apply_terminal_status_from_twilio(
    call: Call,
    twilio_status: str,
    duration_sec: Optional[int] = None,
    *,
    voice_billing_rules: Optional[VoiceBillingRules] = None,
) -> None:
    """Map Twilio terminal status to our Call row (mutates call, does not commit)."""
    twilio_status = (twilio_status or "").lower()
    ai_infra_fail = (call.ended_reason or "") in ("ai_quota", "ai_connect_failed")
    if not ai_infra_fail:
        if twilio_status == "completed":
            if call.started_at:
                call.status = "completed"
            else:
                call.status = "no_answer"
        elif twilio_status in ("busy", "no-answer"):
            call.status = "no_answer"
        elif twilio_status in ("failed", "canceled"):
            call.status = "failed"
    if not call.ended_at:
        call.ended_at = datetime.utcnow()
    had_connection = bool(call.started_at)
    if duration_sec is not None:
        call.twilio_duration_sec = max(0, int(duration_sec))
    elif call.twilio_duration_sec is None:
        call.twilio_duration_sec = None
    call.twilio_billable_duration_sec = compute_twilio_billable_duration_seconds(
        call.status,
        call.twilio_duration_sec,
        had_connection=had_connection,
        rules=voice_billing_rules,
    )
    call.duration = resolve_billable_duration_seconds(call, duration_sec)


def sync_call_with_twilio(call: Call, db: Session, *, force: bool = False) -> bool:
    """
    If call has Twilio SID and Twilio reports a terminal state, update DB.
    Returns True if the call is no longer active.
    """
    if not call.vapi_call_id:
        return False
    cid = str(call.id)
    now = time()
    if (
        not force
        and cid in _twilio_sync_cache
        and (now - _twilio_sync_cache[cid]) < TWILIO_SYNC_CACHE_TTL_SEC
    ):
        return False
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
        if twilio_status in ("completed", "busy", "no-answer", "failed", "canceled"):
            from app.utils.voice_billing_rules import rules_for_call_direction

            dur = int(twilio_call.duration) if twilio_call.duration else None
            rules = rules_for_call_direction(db, call.direction or "outbound")
            apply_terminal_status_from_twilio(call, twilio_status, dur, voice_billing_rules=rules)
            db.commit()
            _twilio_sync_cache.pop(cid, None)
            return True
    except Exception as e:
        logger.debug("Twilio sync skipped for call %s: %s", cid, e)
    _twilio_sync_cache[cid] = now
    return False


def expire_stale_active_calls(db: Session, *, max_age_minutes: int = STALE_ACTIVE_CALL_MINUTES) -> int:
    """Mark very old active-status calls as failed (webhook likely missed). Returns count updated."""
    cutoff = datetime.utcnow() - timedelta(minutes=max_age_minutes)
    stale = (
        db.query(Call)
        .filter(Call.status.in_(ACTIVE_CALL_STATUSES))
        .filter(Call.created_at < cutoff)
        .all()
    )
    n = 0
    for call in stale:
        call.status = "failed"
        call.ended_at = datetime.utcnow()
        call.duration = 0
        call.twilio_duration_sec = 0
        call.twilio_billable_duration_sec = 0
        n += 1
    if n:
        db.commit()
        logger.info("Expired %s stale active call(s) older than %s min", n, max_age_minutes)
    return n


def reconcile_active_calls_for_count(db: Session) -> int:
    """
    Return count of truly active calls after Twilio sync + stale expiry.
    Used by admin dashboard stats.
    """
    expire_stale_active_calls(db)
    active = (
        db.query(Call)
        .filter(Call.status.in_(ACTIVE_CALL_STATUSES))
        .all()
    )
    still = 0
    for call in active:
        if sync_call_with_twilio(call, db):
            continue
        still += 1
    return still
