"""Add price_annually + feature_limits to plans; create addons table.

Revision ID: add_plan_addons_feature_limits
Revises: add_whatsapp_products
Create Date: 2026-03-26

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "add_plan_addons_feature_limits"
down_revision = "add_whatsapp_products"
branch_labels = None
depends_on = None


def _column_exists(conn, table, column):
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name=:t AND column_name=:c"
    ), {"t": table, "c": column})
    return result.fetchone() is not None


def _table_exists(conn, table):
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.tables WHERE table_name=:t"
    ), {"t": table})
    return result.fetchone() is not None


def upgrade():
    conn = op.get_bind()

    # ── plans: add new columns (idempotent) ──────────────────────────────────
    if not _column_exists(conn, "plans", "price_annually"):
        op.add_column("plans", sa.Column("price_annually", sa.Float(), nullable=True))
    if not _column_exists(conn, "plans", "feature_limits"):
        op.add_column("plans", sa.Column("feature_limits", postgresql.JSONB(), nullable=True, server_default="{}"))

    # ── addons table (idempotent) ─────────────────────────────────────────────
    if not _table_exists(conn, "addons"):
        op.create_table(
            "addons",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("slug", sa.String(80), nullable=False),
            sa.Column("feature_key", sa.String(80), nullable=False),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("description", sa.String(500), nullable=True),
            sa.Column("unit", sa.String(50), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("price", sa.Float(), nullable=False, server_default="0"),
            sa.Column("individual_price", sa.Float(), nullable=True),
            sa.Column("is_active", sa.Boolean(), server_default="true"),
            sa.Column("sort_order", sa.Integer(), server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_addons_slug", "addons", ["slug"], unique=True)
        op.create_index("ix_addons_feature_key", "addons", ["feature_key"])


def downgrade():
    conn = op.get_bind()
    if _table_exists(conn, "addons"):
        op.drop_index("ix_addons_feature_key", table_name="addons")
        op.drop_index("ix_addons_slug", table_name="addons")
        op.drop_table("addons")
    if _column_exists(conn, "plans", "feature_limits"):
        op.drop_column("plans", "feature_limits")
    if _column_exists(conn, "plans", "price_annually"):
        op.drop_column("plans", "price_annually")
