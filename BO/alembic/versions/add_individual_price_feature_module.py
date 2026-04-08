"""Add individual_price_usd to feature_module_properties.

Revision ID: indiv_price_feat_module (max 32 chars for alembic_version)
Revises: modules_providers_plan_builder
"""
import sqlalchemy as sa
from alembic import op

revision = "indiv_price_feat_module"
down_revision = "modules_providers_plan_builder"
branch_labels = None
depends_on = None


def _column_exists(conn, table, column):
    r = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns WHERE table_name=:t AND column_name=:c"
        ),
        {"t": table, "c": column},
    )
    return r.fetchone() is not None


def upgrade():
    conn = op.get_bind()
    if not _column_exists(conn, "feature_module_properties", "individual_price_usd"):
        op.add_column(
            "feature_module_properties",
            sa.Column(
                "individual_price_usd",
                sa.Float(),
                nullable=False,
                server_default="0",
            ),
        )


def downgrade():
    conn = op.get_bind()
    if _column_exists(conn, "feature_module_properties", "individual_price_usd"):
        op.drop_column("feature_module_properties", "individual_price_usd")
