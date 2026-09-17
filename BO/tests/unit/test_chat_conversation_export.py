"""Tests for WhatsApp numbers CSV export."""
import csv
import io
from unittest.mock import MagicMock
from uuid import uuid4

from app.models.chat_conversation import ChatConversation
from app.services.chat_conversation_service import export_whatsapp_chats_csv


def test_export_whatsapp_chats_csv_lists_unique_phones_only():
    tenant_id = uuid4()
    project_id = uuid4()
    db = MagicMock()

    convs = [
        ChatConversation(
            id=uuid4(),
            tenant_id=tenant_id,
            chat_project_id=project_id,
            channel="whatsapp",
            customer_phone="923001234567",
            status="active",
        ),
        ChatConversation(
            id=uuid4(),
            tenant_id=tenant_id,
            chat_project_id=project_id,
            channel="whatsapp",
            customer_phone="923001234567",
            status="closed",
        ),
        ChatConversation(
            id=uuid4(),
            tenant_id=tenant_id,
            chat_project_id=project_id,
            channel="whatsapp",
            customer_phone="923009876543",
            status="active",
        ),
    ]

    conv_query = MagicMock()
    conv_query.filter.return_value = conv_query
    conv_query.order_by.return_value = conv_query
    conv_query.all.return_value = convs

    from app.services import chat_conversation_service

    original = chat_conversation_service.conversation_list_query
    chat_conversation_service.conversation_list_query = lambda *a, **k: conv_query
    try:
        csv_text = export_whatsapp_chats_csv(db, tenant_id, project_id)
    finally:
        chat_conversation_service.conversation_list_query = original

    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0] == ["phone"]
    assert rows[1:] == [["923001234567"], ["923009876543"]]
