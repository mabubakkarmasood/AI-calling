"""Add users.full_platform_access for dev / internal bypass of subscription features.

Revision ID: add_user_full_platform_access
Revises: add_plan_addons_feature_limits
"""
from alembic import op
import sqlalchemy as sa


revision = "add_user_full_platform_access"
down_revision = "add_plan_addons_feature_limits"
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
    if not _column_exists(conn, "users", "full_platform_access"):
        op.add_column(
            "users",
            sa.Column("full_platform_access", sa.Boolean(), nullable=False, server_default="false"),
        )
        op.execute(sa.text("ALTER TABLE users ALTER COLUMN full_platform_access DROP DEFAULT"))


def downgrade():
    conn = op.get_bind()
    if _column_exists(conn, "users", "full_platform_access"):
        op.drop_column("users", "full_platform_access")
