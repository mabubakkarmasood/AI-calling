"""promo_codes: optional package + billing period scope for checkout coupons.

Revision ID: promo_code_scope_v1
Revises: tenant_contact_addr_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "promo_code_scope_v1"
down_revision = "tenant_contact_addr_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "promo_codes",
        sa.Column("apply_all_packages", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "promo_codes",
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "promo_codes",
        sa.Column("apply_all_billing_periods", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "promo_codes",
        sa.Column("allowed_billing_period_months", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_foreign_key(
        "fk_promo_codes_plan_id_plans",
        "promo_codes",
        "plans",
        ["plan_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_promo_codes_plan_id", "promo_codes", ["plan_id"], unique=False)


def downgrade():
    op.drop_index("ix_promo_codes_plan_id", table_name="promo_codes")
    op.drop_constraint("fk_promo_codes_plan_id_plans", "promo_codes", type_="foreignkey")
    op.drop_column("promo_codes", "allowed_billing_period_months")
    op.drop_column("promo_codes", "apply_all_billing_periods")
    op.drop_column("promo_codes", "plan_id")
    op.drop_column("promo_codes", "apply_all_packages")
