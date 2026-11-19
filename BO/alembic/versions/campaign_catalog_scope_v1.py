"""Campaign optional product catalog + catalog knowledge document."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "campaign_catalog_scope_v1"
down_revision = "campaign_knowledge_document_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column(
            "product_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("product_projects.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "campaigns",
        sa.Column(
            "catalog_knowledge_document_id",
            UUID(as_uuid=True),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_campaigns_product_project_id", "campaigns", ["product_project_id"])
    op.create_index(
        "ix_campaigns_catalog_knowledge_document_id",
        "campaigns",
        ["catalog_knowledge_document_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_campaigns_catalog_knowledge_document_id", table_name="campaigns")
    op.drop_index("ix_campaigns_product_project_id", table_name="campaigns")
    op.drop_column("campaigns", "catalog_knowledge_document_id")
    op.drop_column("campaigns", "product_project_id")
