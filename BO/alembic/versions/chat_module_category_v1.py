"""Consolidate Messaging, E-commerce, and Customer Support admin modules into Chat.

Revision ID: chat_module_category_v1
Revises: chat_token_pool_v2
"""
from alembic import op

revision = "chat_module_category_v1"
down_revision = "chat_token_pool_v2"
branch_labels = None
depends_on = None

_CHAT_KEYS = (
    "chat_projects",
    "embed_chat_widget",
    "chat_conversations",
    "whatsapp",
    "bulk_email",
    "products_catalog",
    "product_projects",
    "ecommerce_orders",
)

_OLD_CATEGORIES = ("Messaging", "E-commerce", "Customer Support")


def upgrade() -> None:
    keys_sql = ", ".join(f"'{k}'" for k in _CHAT_KEYS)
    cats_sql = ", ".join(f"'{c}'" for c in _OLD_CATEGORIES)

    op.execute(
        f"""
        UPDATE feature_module_properties
        SET category = 'Chat'
        WHERE category IN ({cats_sql})
           OR feature_key IN ({keys_sql})
        """
    )

    op.execute(
        """
        UPDATE feature_module_properties
        SET is_active = false
        WHERE feature_key = 'customer_support_mode'
        """
    )

    op.execute(
        """
        UPDATE feature_module_properties
        SET
            label = 'Chat Widget & Token Pool',
            description = 'Embeddable AI chat widget; monthly subscription token pool with per-project allocation and addon top-ups',
            price_unit = COALESCE(NULLIF(price_unit, ''), 'per_month')
        WHERE feature_key = 'embed_chat_widget'
        """
    )

    op.execute(
        """
        INSERT INTO feature_module_properties (
            id, feature_key, category, label, description, price_unit,
            base_price_usd, individual_price_usd, data_limit_default, data_limit_unit,
            extra_metadata, sort_order, is_active, created_at, updated_at
        )
        SELECT
            gen_random_uuid(),
            'chat_conversations',
            'Chat',
            'Chat Records & Live Handoff',
            'Conversation history, staff inbox, and human handoff for embed and WhatsApp chat',
            'flat',
            0, 0, NULL, NULL, NULL,
            COALESCE((SELECT MAX(sort_order) FROM feature_module_properties), 0) + 1,
            true,
            NOW(), NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM feature_module_properties WHERE feature_key = 'chat_conversations'
        )
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE feature_module_properties SET category = 'Messaging'
        WHERE feature_key IN ('whatsapp', 'bulk_email')
        """
    )
    op.execute(
        """
        UPDATE feature_module_properties SET category = 'E-commerce'
        WHERE feature_key IN ('products_catalog', 'product_projects', 'ecommerce_orders')
        """
    )
    op.execute(
        """
        UPDATE feature_module_properties SET category = 'Customer Support'
        WHERE feature_key IN ('chat_projects', 'embed_chat_widget')
        """
    )
    op.execute(
        """
        UPDATE feature_module_properties SET is_active = true
        WHERE feature_key = 'customer_support_mode'
        """
    )
    op.execute(
        """
        DELETE FROM feature_module_properties WHERE feature_key = 'chat_conversations'
        """
    )
