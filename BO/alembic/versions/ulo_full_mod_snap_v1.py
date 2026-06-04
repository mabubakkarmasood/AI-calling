"""usage_log_orders: full feature_module_properties snapshot per purchase (additive).

Revision ID: ulo_full_mod_snap_v1
Revises: tenant_fm_rates_snap_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "ulo_full_mod_snap_v1"
down_revision = "tenant_fm_rates_snap_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "usage_log_orders",
        sa.Column("feature_module_catalog_snapshot", JSONB(), nullable=True),
    )


def downgrade():
    op.drop_column("usage_log_orders", "feature_module_catalog_snapshot")
