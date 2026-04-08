"""Add admin panel: admin_users, plans, promo_codes

Revision ID: add_admin_panel
Revises: add_tenant_email_provider
Create Date: 2026-03-01

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "add_admin_panel"
down_revision = "add_tenant_email_provider"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admin_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(50), default="admin"),
        sa.Column("permissions", postgresql.JSONB(), default=list),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_admin_users_email", "admin_users", ["email"], unique=True)

    op.create_table(
        "plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(50), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("price_monthly", sa.Float(), default=0),
        sa.Column("max_calls_per_month", sa.Integer(), default=0),
        sa.Column("max_documents", sa.Integer(), default=0),
        sa.Column("features", postgresql.JSONB(), default=list),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("sort_order", sa.Integer(), default=0),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_plans_slug", "plans", ["slug"], unique=True)

    op.create_table(
        "promo_codes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("discount_type", sa.String(20), nullable=False),
        sa.Column("discount_value", sa.Float(), nullable=False),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column("used_count", sa.Integer(), default=0),
        sa.Column("valid_from", sa.DateTime(), nullable=True),
        sa.Column("valid_until", sa.DateTime(), nullable=True),
        sa.Column("is_active", sa.Boolean(), default=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_promo_codes_code", "promo_codes", ["code"], unique=True)

    # Seed default plans
    conn = op.get_bind()
    conn.execute(sa.text("""
        INSERT INTO plans (id, slug, name, price_monthly, max_calls_per_month, max_documents, features, is_active, sort_order, created_at, updated_at)
        VALUES
        (gen_random_uuid(), 'free', 'Free', 0, 0, 0, '["No calls", "No documents", "Basic features"]', true, 0, now(), now()),
        (gen_random_uuid(), 'starter', 'Starter', 49, 500, 10, '["500 calls/month", "10 documents", "Google Sheets", "Email support"]', true, 1, now(), now()),
        (gen_random_uuid(), 'pro', 'Professional', 149, 2000, 50, '["2,000 calls/month", "50 documents", "All integrations", "Priority support"]', true, 2, now(), now()),
        (gen_random_uuid(), 'enterprise', 'Enterprise', 499, 10000, 500, '["10,000 calls/month", "Unlimited documents", "Custom voice", "Dedicated support", "SLA"]', true, 3, now(), now())
    """))


def downgrade():
    op.drop_table("promo_codes")
    op.drop_table("plans")
    op.drop_index("ix_admin_users_email", table_name="admin_users")
    op.drop_table("admin_users")
