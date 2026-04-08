"""add unique constraint leads(tenant_id, phone) and optional tenant Twilio

Revision ID: k5l6m7n8o9p0
Revises: j4k5l6m7n8o9
Create Date: 2026-02-09

"""
from alembic import op
import sqlalchemy as sa

revision = "k5l6m7n8o9p0"
down_revision = "j4k5l6m7n8o9"
branch_labels = None
depends_on = None


def _normalize_phone_for_unique(conn, col_name="phone"):
    """Normalize phone to digits for uniqueness (optional). We use raw phone as unique."""
    pass  # We keep phone as-is; tenant can normalize in app if needed


def upgrade() -> None:
    # 1) Deduplicate: keep one lead per (tenant_id, phone), delete the rest (keep oldest by id)
    conn = op.get_bind()
    # PostgreSQL: delete duplicates keeping the row with min(id) per (tenant_id, phone)
    conn.execute(sa.text("""
        DELETE FROM leads a
        USING leads b
        WHERE a.tenant_id = b.tenant_id AND a.phone = b.phone AND a.id > b.id
    """))
    # 2) Add unique constraint
    op.create_unique_constraint(
        "uq_leads_tenant_phone",
        "leads",
        ["tenant_id", "phone"],
    )
    # 3) Optional: tenant-level Twilio (for multi-account scale)
    op.add_column("tenants", sa.Column("twilio_account_sid", sa.String(255), nullable=True))
    op.add_column("tenants", sa.Column("twilio_auth_token_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_constraint("uq_leads_tenant_phone", "leads", type_="unique")
    op.drop_column("tenants", "twilio_auth_token_encrypted")
    op.drop_column("tenants", "twilio_account_sid")
