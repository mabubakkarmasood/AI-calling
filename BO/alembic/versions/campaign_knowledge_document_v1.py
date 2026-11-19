"""Add per-campaign calling knowledge document."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "campaign_knowledge_document_v1"
down_revision = "chat_live_agent_available_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column(
            "knowledge_document_id",
            UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_campaigns_knowledge_document_id",
        "campaigns",
        ["knowledge_document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_campaigns_knowledge_document_id", table_name="campaigns")
    op.drop_column("campaigns", "knowledge_document_id")
