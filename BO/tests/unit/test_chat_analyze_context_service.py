"""Unit tests for analyze context pack."""
from uuid import uuid4

from app.services.chat_analyze_context_service import build_analyze_context_pack


class _FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._result


class _FakeDB:
    def __init__(self, project=None, rollup=None):
        self._project = project
        self._rollup = rollup

    def query(self, model):
        name = getattr(model, "__name__", str(model))
        if name == "ChatProject":
            return _FakeQuery(self._project)
        if name == "AnalyticsNumberRollup":
            return _FakeQuery(self._rollup)
        return _FakeQuery(None)


def test_customer_intent_hint_only_for_whatsapp():
    project_id = uuid4()
    db = _FakeDB(project=object())
    pack = build_analyze_context_pack(
        db,
        project_id,
        customer_phone="+923001234567",
        channel="embed",
    )
    assert "WhatsApp customer" not in pack


def test_customer_intent_hint_included_for_known_whatsapp_number():
    project_id = uuid4()

    class Rollup:
        message_count = 5
        shop_count = 2
        intent_score_rule = 60.0
        intent_score_ml = 72.0
        confidence = "medium"

    class Project:
        analytics_force_rules_only = False

    db = _FakeDB(project=Project(), rollup=Rollup())
    pack = build_analyze_context_pack(
        db,
        project_id,
        customer_phone="+923001234567",
        channel="whatsapp",
    )
    assert "shopping-intent score" in pack
    assert "Past product searches" in pack
