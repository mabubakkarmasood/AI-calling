"""Feature module properties, service providers, tenant subscription snapshots, plan builder lines.

Revision ID: modules_providers_plan_builder
Revises: add_user_full_platform_access
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "modules_providers_plan_builder"
down_revision = "add_user_full_platform_access"
branch_labels = None
depends_on = None


def _table_exists(conn, name):
    r = conn.execute(
        sa.text("SELECT 1 FROM information_schema.tables WHERE table_name=:n"),
        {"n": name},
    )
    return r.fetchone() is not None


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

    if not _table_exists(conn, "feature_module_properties"):
        op.create_table(
            "feature_module_properties",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("feature_key", sa.String(100), nullable=False, unique=True),
            sa.Column("category", sa.String(100), nullable=False),
            sa.Column("label", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("price_unit", sa.String(50), nullable=False, server_default="flat"),
            sa.Column("base_price_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("data_limit_default", sa.Integer(), nullable=True),
            sa.Column("data_limit_unit", sa.String(50), nullable=True),
            sa.Column("extra_metadata", postgresql.JSONB(), nullable=True),
            sa.Column("sort_order", sa.Integer(), server_default="0"),
            sa.Column("is_active", sa.Boolean(), server_default="true"),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()")),
        )
        op.create_index("ix_feature_module_properties_category", "feature_module_properties", ["category"])
        op.create_index("ix_feature_module_properties_feature_key", "feature_module_properties", ["feature_key"])

    if not _table_exists(conn, "service_providers"):
        op.create_table(
            "service_providers",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("slug", sa.String(80), nullable=False, unique=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("website_url", sa.String(500), nullable=True),
            sa.Column("features_served", postgresql.JSONB(), nullable=True),
            sa.Column("sort_order", sa.Integer(), server_default="0"),
            sa.Column("is_active", sa.Boolean(), server_default="true"),
            sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()")),
        )
        op.create_index("ix_service_providers_slug", "service_providers", ["slug"])

    if not _column_exists(conn, "tenants", "subscription_entitlement_id"):
        op.add_column(
            "tenants",
            sa.Column("subscription_entitlement_id", postgresql.UUID(as_uuid=True), nullable=True),
        )
        op.create_index("ix_tenants_subscription_entitlement_id", "tenants", ["subscription_entitlement_id"])

    if not _column_exists(conn, "tenants", "subscription_plan_snapshot"):
        op.add_column(
            "tenants",
            sa.Column("subscription_plan_snapshot", postgresql.JSONB(), nullable=True),
        )

    if not _column_exists(conn, "plans", "builder_line_items"):
        op.add_column(
            "plans",
            sa.Column("builder_line_items", postgresql.JSONB(), nullable=True),
        )


def downgrade():
    conn = op.get_bind()
    if _column_exists(conn, "plans", "builder_line_items"):
        op.drop_column("plans", "builder_line_items")
    if _column_exists(conn, "tenants", "subscription_plan_snapshot"):
        op.drop_column("tenants", "subscription_plan_snapshot")
    if _column_exists(conn, "tenants", "subscription_entitlement_id"):
        op.drop_index("ix_tenants_subscription_entitlement_id", table_name="tenants")
        op.drop_column("tenants", "subscription_entitlement_id")
    if _table_exists(conn, "service_providers"):
        op.drop_table("service_providers")
    if _table_exists(conn, "feature_module_properties"):
        op.drop_table("feature_module_properties")
