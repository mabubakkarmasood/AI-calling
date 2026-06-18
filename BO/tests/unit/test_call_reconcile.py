"""Call terminal status and billable duration."""
from datetime import datetime
from uuid import uuid4

from app.models.call import Call
from app.services.call_reconcile import (
    apply_terminal_status_from_twilio,
    compute_twilio_billable_duration_seconds,
    resolve_billable_duration_seconds,
)
from app.utils.voice_billing_rules import VoiceBillingRules


def _call(**kwargs) -> Call:
    c = Call(
        tenant_id=kwargs.get("tenant_id", uuid4()),
        status=kwargs.get("status", "ringing"),
    )
    c.started_at = kwargs.get("started_at")
    c.ended_at = kwargs.get("ended_at")
    c.duration = kwargs.get("duration")
    return c


def test_no_answer_twilio_completed_without_pickup_zeros_duration():
    call = _call()
    apply_terminal_status_from_twilio(call, "completed", 13)
    assert call.status == "no_answer"
    assert call.duration == 0
    assert call.twilio_duration_sec == 13
    assert call.twilio_billable_duration_sec == 60


def test_no_answer_twilio_no_answer_zeros_duration():
    call = _call()
    apply_terminal_status_from_twilio(call, "no-answer", 13)
    assert call.status == "no_answer"
    assert call.duration == 0
    assert call.twilio_billable_duration_sec == 60


def test_completed_with_pickup_keeps_talk_duration():
    started = datetime(2026, 6, 4, 9, 16, 0)
    ended = datetime(2026, 6, 4, 9, 18, 30)
    call = _call(started_at=started, ended_at=ended)
    apply_terminal_status_from_twilio(call, "completed", 150)
    assert call.status == "completed"
    assert call.duration == 150
    assert call.twilio_billable_duration_sec == 180


def test_compute_twilio_billable_no_answer_zero_duration():
    assert compute_twilio_billable_duration_seconds("no_answer", 0) == 60


def test_compute_twilio_billable_answered_rounds_up_to_minute():
    assert compute_twilio_billable_duration_seconds("completed", 90, had_connection=True) == 120


def test_compute_twilio_billable_uses_admin_module_rules():
    rules = VoiceBillingRules(min_billable_sec=20, billing_block_sec=30)
    assert compute_twilio_billable_duration_seconds("no_answer", 5, rules=rules) == 30
    assert compute_twilio_billable_duration_seconds("completed", 45, had_connection=True, rules=rules) == 60


def test_completed_uses_started_to_ended_when_twilio_missing():
    started = datetime(2026, 6, 4, 9, 16, 0)
    ended = datetime(2026, 6, 4, 9, 16, 45)
    call = _call(started_at=started, ended_at=ended)
    apply_terminal_status_from_twilio(call, "completed", None)
    assert call.duration == 45
