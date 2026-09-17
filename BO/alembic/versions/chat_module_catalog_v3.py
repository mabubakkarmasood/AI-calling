"""Chat billing v3 - KB under Chat, retire order taking, strip flat fee from metadata.

Revision ID: chat_module_catalog_v3
Revises: chat_module_catalog_v2
"""
from alembic import op

revision = "chat_module_catalog_v3"
down_revision = "chat_module_catalog_v2"
branch_labels = None
depends_on = None

_RETIRED = ("customer_support_mode", "whatsapp", "chat_conversations", "ecommerce_orders")


def upgrade() -> None:
    for key in _RETIRED:
        op.execute(
            f"""
            UPDATE feature_module_properties
            SET is_active = false
            WHERE feature_key = '{key}'
            """
        )

    op.execute(
        """
        UPDATE feature_module_properties
        SET
            category = 'Chat',
            label = 'Chat Knowledge Base',
            description = 'Documents per chat project - per document (price × doc limit).',
            price_unit = CASE WHEN price_unit = 'flat' THEN 'per_unit' ELSE price_unit END,
            data_limit_unit = 'documents'
        WHERE feature_key = 'knowledge_base_chat'
        """
    )

    op.execute(
        """
        UPDATE feature_module_properties
        SET price_unit = 'per_month'
        WHERE price_unit = 'flat' AND is_active = true
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE feature_module_properties
        SET category = 'Knowledge Base'
        WHERE feature_key = 'knowledge_base_chat'
        """
    )
