"""tenant_usage.feature_usage_counts JSONB for meters without entity rows (e.g. csv_import).

Revision ID: tu_feat_counts_v1
Revises: can_ap_stlm_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "tu_feat_counts_v1"
down_revision = "can_ap_stlm_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tenant_usage",
        sa.Column(
            "feature_usage_counts",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("tenant_usage", "feature_usage_counts")
