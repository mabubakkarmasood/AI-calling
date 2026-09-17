"""WhatsApp blocked numbers per chat project.

Revision ID: whatsapp_blocked_numbers_v1
Revises: catalog_checkout_base_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "whatsapp_blocked_numbers_v1"
down_revision = "catalog_checkout_base_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "whatsapp_blocked_numbers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("phone_e164", sa.String(32), nullable=False),
        sa.Column("blocked_by", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocked_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "chat_project_id",
            "phone_e164",
            name="uq_whatsapp_blocked_project_phone",
        ),
    )
    op.create_index(
        "ix_whatsapp_blocked_numbers_tenant_id",
        "whatsapp_blocked_numbers",
        ["tenant_id"],
    )
    op.create_index(
        "ix_whatsapp_blocked_numbers_chat_project_id",
        "whatsapp_blocked_numbers",
        ["chat_project_id"],
    )
    op.create_index(
        "ix_whatsapp_blocked_numbers_phone_e164",
        "whatsapp_blocked_numbers",
        ["phone_e164"],
    )


def downgrade() -> None:
    op.drop_table("whatsapp_blocked_numbers")
