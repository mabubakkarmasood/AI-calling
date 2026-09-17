"""WhatsApp contact registry per chat project.

Revision ID: chat_project_contacts_v1
Revises: catalog_single_cache_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "chat_project_contacts_v1"
down_revision = "catalog_single_cache_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_project_contacts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("phone_e164", sa.String(32), nullable=False),
        sa.Column("label", sa.String(255), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_message_preview", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_project_id", "phone_e164", name="uq_chat_project_contacts_phone"),
    )
    op.create_index("ix_chat_project_contacts_tenant", "chat_project_contacts", ["tenant_id"])
    op.create_index("ix_chat_project_contacts_project", "chat_project_contacts", ["chat_project_id"])
    op.create_index("ix_chat_project_contacts_last_seen", "chat_project_contacts", ["last_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_chat_project_contacts_last_seen", table_name="chat_project_contacts")
    op.drop_index("ix_chat_project_contacts_project", table_name="chat_project_contacts")
    op.drop_index("ix_chat_project_contacts_tenant", table_name="chat_project_contacts")
    op.drop_table("chat_project_contacts")
