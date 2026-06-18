"""Follow-up call metering — calls placed, not campaigns created."""
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.call import Call
from app.models.campaign import Campaign
from app.services.feature_usage_catalog import FEATURE_USAGE_REGISTRY, MeasureType
from app.utils.follow_up_call_metering import (
    FOLLOWUP_CAMPAIGN_TYPE,
    FOLLOW_UP_CALL_TYPE,
    call_qualifies_as_follow_up,
    default_call_type_for_campaign,
    is_follow_up_call_request,
)


def test_catalog_follow_up_calls_uses_calls_table():
    spec = FEATURE_USAGE_REGISTRY["follow_up_calls"]
    assert spec.measure_type == MeasureType.CALLS_TABLE
    assert spec.calls_table_mode == "follow_up_outbound"
    assert spec.limit_unit == "calls"


def test_is_follow_up_call_request_by_call_type():
    db = MagicMock()
    tenant_id = uuid4()
    assert is_follow_up_call_request(FOLLOW_UP_CALL_TYPE, None, db, tenant_id) is True
    assert is_follow_up_call_request("cold_call", None, db, tenant_id) is False
    db.query.assert_not_called()


def test_is_follow_up_call_request_by_followup_campaign():
    db = MagicMock()
    tenant_id = uuid4()
    camp_id = uuid4()
    camp = Campaign(campaign_type=FOLLOWUP_CAMPAIGN_TYPE)
    db.query.return_value.filter.return_value.first.return_value = camp
    assert is_follow_up_call_request("cold_call", camp_id, db, tenant_id) is True


def test_default_call_type_for_campaign():
    fu = Campaign(campaign_type=FOLLOWUP_CAMPAIGN_TYPE)
    cold = Campaign(campaign_type="new_leads")
    assert default_call_type_for_campaign(fu) == FOLLOW_UP_CALL_TYPE
    assert default_call_type_for_campaign(cold) == "cold_call"


def test_call_qualifies_as_follow_up_by_type():
    db = MagicMock()
    call = Call(direction="outbound", call_type=FOLLOW_UP_CALL_TYPE)
    assert call_qualifies_as_follow_up(call, db) is True
    db.query.assert_not_called()


def test_call_qualifies_as_follow_up_by_campaign():
    db = MagicMock()
    camp_id = uuid4()
    call = Call(direction="outbound", call_type="cold_call", campaign_id=camp_id)
    db.query.return_value.filter.return_value.first.return_value = Campaign(
        campaign_type=FOLLOWUP_CAMPAIGN_TYPE
    )
    assert call_qualifies_as_follow_up(call, db) is True


def test_call_does_not_qualify_for_cold_campaign():
    db = MagicMock()
    camp_id = uuid4()
    call = Call(direction="outbound", call_type="cold_call", campaign_id=camp_id)
    db.query.return_value.filter.return_value.first.return_value = Campaign(
        campaign_type="new_leads"
    )
    assert call_qualifies_as_follow_up(call, db) is False

