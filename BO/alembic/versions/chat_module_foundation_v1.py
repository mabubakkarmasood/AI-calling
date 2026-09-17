"""Chat module foundation: project domains, catalog store domain, FAQ cache table.

Revision ID: chat_module_foundation_v1
Revises: product_store_link_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "chat_module_foundation_v1"
down_revision = "product_store_link_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_projects", sa.Column("company_domain", sa.String(512), nullable=True))
    op.add_column("product_projects", sa.Column("store_domain", sa.String(512), nullable=True))

    op.create_table(
        "faq_entries",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chat_project_id", UUID(as_uuid=True), sa.ForeignKey("chat_projects.id", ondelete="CASCADE"), nullable=True),
        sa.Column("product_project_id", UUID(as_uuid=True), sa.ForeignKey("product_projects.id", ondelete="CASCADE"), nullable=True),
        sa.Column("document_id", UUID(as_uuid=True), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=True),
        sa.Column("product_id", UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("question_embedding", JSONB(), nullable=True),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="kb_document"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_faq_entries_tenant_id", "faq_entries", ["tenant_id"])
    op.create_index("ix_faq_entries_chat_project_id", "faq_entries", ["chat_project_id"])
    op.create_index("ix_faq_entries_product_project_id", "faq_entries", ["product_project_id"])


def downgrade() -> None:
    op.drop_index("ix_faq_entries_product_project_id", table_name="faq_entries")
    op.drop_index("ix_faq_entries_chat_project_id", table_name="faq_entries")
    op.drop_index("ix_faq_entries_tenant_id", table_name="faq_entries")
    op.drop_table("faq_entries")
    op.drop_column("product_projects", "store_domain")
    op.drop_column("chat_projects", "company_domain")
