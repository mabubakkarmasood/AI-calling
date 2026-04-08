"""Add package_promotions for plan-based marketing windows.

Revision ID: pkg_promos_v1
Revises: indiv_price_feat_module
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "pkg_promos_v1"
down_revision = "indiv_price_feat_module"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "package_promotions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_package_promotions_plan_id", "package_promotions", ["plan_id"])


def downgrade():
    op.drop_index("ix_package_promotions_plan_id", table_name="package_promotions")
    op.drop_table("package_promotions")
