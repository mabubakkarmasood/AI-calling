"""Unit tests for admin revenue overview."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.addon_order import AddonOrder
from app.models.chat_token_addon_purchase import ChatTokenAddonPurchase
from app.services.admin_revenue_service import (
    _collect_deduped_addon_lines,
    _plan_status,
    _snapshot_mrr,
)


def test_collect_deduped_addon_lines_skips_duplicate_stripe_session():
    tenant_id = uuid4()
    session_id = "cs_test_session_123"
    order = SimpleNamespace(
        id=uuid4(),
        stripe_session_id=session_id,
        tenant_id=tenant_id,
        addon_slug="chat-tokens-10k",
        addon_name="10,000 Chat Tokens",
        feature_key="embed_chat_widget",
        amount_cents=1000,
        occurred_at=datetime(2026, 7, 6, 12, 0, 0),
        credit_amount=10000,
        pack_quantity=10000,
        status="paid",
    )
    duplicate_token = SimpleNamespace(
        id=uuid4(),
        stripe_session_id=session_id,
        tenant_id=tenant_id,
        addon_slug="chat-tokens-10k",
        token_amount=10000,
        amount_cents=1000,
        created_at=datetime(2026, 7, 6, 12, 0, 0),
    )

    db = MagicMock()

    def query_side_effect(model):
        q = MagicMock()
        q.filter.return_value = q
        if model is AddonOrder:
            q.all.return_value = [order]
        elif model is ChatTokenAddonPurchase:
            q.all.return_value = [duplicate_token]
        else:
            q.all.return_value = []
        return q

    db.query.side_effect = query_side_effect

    lines = _collect_deduped_addon_lines(db, tenant_id=tenant_id)
    assert len(lines) == 1
    assert lines[0]["amount"] == 10.0
    assert lines[0]["addon_name"] == "10,000 Chat Tokens"


def test_snapshot_mrr_uses_monthly_rate_in_snapshot():
    tenant = SimpleNamespace(
        subscription_plan_snapshot={
            "price_monthly": 100.0,
            "billing_period_months": 3,
            "plan_name": "Pro 3mo",
        }
    )
    assert _snapshot_mrr(tenant, None) == 100.0


def test_snapshot_mrr_falls_back_to_builder_lines():
    tenant = SimpleNamespace(
        subscription_plan_snapshot={
            "builder_line_items": [
                {"feature_key": "outbound_calling", "sell_price": 40},
                {"feature_key": "embed_chat_widget", "sell_price": 60},
            ],
            "billing_period_months": 1,
        }
    )
    assert _snapshot_mrr(tenant, None) == 100.0


def test_snapshot_mrr_falls_back_to_plan_catalog():
    tenant = SimpleNamespace(subscription_plan_snapshot=None)
    plan = SimpleNamespace(price_monthly=90.0, billing_period_months=3)
    assert _snapshot_mrr(tenant, plan) == 90.0


def test_plan_status_deleted_when_no_plan_row():
    assert _plan_status("old-pack", None) == "deleted"


def test_plan_status_deactivated():
    plan = SimpleNamespace(is_active=False)
    assert _plan_status("pro", plan) == "deactivated"


def test_plan_status_active():
    plan = SimpleNamespace(is_active=True)
    assert _plan_status("pro", plan) == "active"
