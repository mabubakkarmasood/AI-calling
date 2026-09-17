"""Per-tenant/project WhatsApp welcome template for embed outbound.

Revision ID: whatsapp_welcome_template_v1
Revises: whatsapp_blocked_numbers_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "whatsapp_welcome_template_v1"
down_revision = "whatsapp_blocked_numbers_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("tenants", "chat_projects"):
        op.add_column(
            table,
            sa.Column("whatsapp_welcome_template_name", sa.String(128), nullable=True),
        )
        op.add_column(
            table,
            sa.Column("whatsapp_welcome_template_language", sa.String(10), nullable=True),
        )


def downgrade() -> None:
    for table in ("tenants", "chat_projects"):
        op.drop_column(table, "whatsapp_welcome_template_language")
        op.drop_column(table, "whatsapp_welcome_template_name")
