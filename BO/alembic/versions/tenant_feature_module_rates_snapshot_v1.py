"""Tenants: freeze feature module catalog rates at plan apply (usage log / economics).

Revision ID: tenant_fm_rates_snap_v1 (<=32 chars for alembic_version.version_num)
Revises: usage_log_orders_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "tenant_fm_rates_snap_v1"
down_revision = "usage_log_orders_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "tenants",
        sa.Column("feature_module_rates_snapshot", JSONB(), nullable=True),
    )
    op.add_column(
        "tenants",
        sa.Column("feature_module_rates_captured_at", sa.DateTime(), nullable=True),
    )
    # Backfill from latest usage_log_orders row per tenant (historical frozen rates).
    op.execute(
        sa.text(
            """
            UPDATE tenants t SET
                feature_module_rates_snapshot = ulo.rates,
                feature_module_rates_captured_at = ulo.occ_at
            FROM (
                SELECT DISTINCT ON (tenant_id)
                    tenant_id,
                    feature_rates_snapshot AS rates,
                    occurred_at AS occ_at
                FROM usage_log_orders
                WHERE feature_rates_snapshot IS NOT NULL
                  AND feature_rates_snapshot::text != '{}'::text
                ORDER BY tenant_id, occurred_at DESC NULLS LAST, created_at DESC
            ) ulo
            WHERE t.id = ulo.tenant_id
              AND (t.feature_module_rates_snapshot IS NULL
                   OR t.feature_module_rates_snapshot::text = '{}'::text)
            """
        )
    )


def downgrade():
    op.drop_column("tenants", "feature_module_rates_captured_at")
    op.drop_column("tenants", "feature_module_rates_snapshot")
