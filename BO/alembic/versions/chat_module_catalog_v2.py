"""Trim Chat admin catalog: Email module, retire whatsapp/chat_conversations, slot pricing.

Revision ID: chat_module_catalog_v2
Revises: chat_module_category_v1
"""
from alembic import op

revision = "chat_module_catalog_v2"
down_revision = "chat_module_category_v1"
branch_labels = None
depends_on = None

_RETIRED = ("customer_support_mode", "whatsapp", "chat_conversations")


def upgrade() -> None:
    op.execute(
        """
        UPDATE feature_module_properties
        SET category = 'Email', is_active = true
        WHERE feature_key = 'bulk_email'
        """
    )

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
            label = 'Chat Tokens (Subscription Pool)',
            description = 'Monthly token allowance for AI chat replies (embed + WhatsApp). FAQ cache = 5 tokens. Allocate to projects; buy add-ons separately.',
            price_unit = 'per_month',
            data_limit_unit = 'tokens'
        WHERE feature_key = 'embed_chat_widget'
        """
    )

    op.execute(
        """
        UPDATE feature_module_properties
        SET
            label = 'Chat Agent Projects',
            description = 'Agency chat agents (embed + WhatsApp + handoff). Price × project limit (e.g. $2 × 5 = $10). Records & handoff included.',
            price_unit = 'per_unit',
            data_limit_unit = 'projects',
            data_limit_default = COALESCE(data_limit_default, 5)
        WHERE feature_key = 'chat_projects'
        """
    )

    op.execute(
        """
        UPDATE feature_module_properties
        SET
            label = 'Product Catalog Projects',
            description = 'Separate product stores per client. Price × catalog limit (e.g. $2 × 5 = $10).',
            price_unit = 'per_unit',
            data_limit_unit = 'catalogs',
            data_limit_default = COALESCE(data_limit_default, 5)
        WHERE feature_key = 'product_projects'
        """
    )

    op.execute(
        """
        UPDATE feature_module_properties
        SET
            label = 'Product Catalog',
            description = 'Max products per catalog - per-product pricing only (no flat fee).',
            price_unit = CASE WHEN price_unit = 'flat' THEN 'per_unit' ELSE price_unit END,
            data_limit_unit = 'products'
        WHERE feature_key = 'products_catalog'
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE feature_module_properties SET category = 'Chat'
        WHERE feature_key = 'bulk_email'
        """
    )
    for key in ("whatsapp", "chat_conversations", "customer_support_mode"):
        op.execute(
            f"""
            UPDATE feature_module_properties SET is_active = true
            WHERE feature_key = '{key}'
            """
        )
