"""add agent_voice_preset to tenants

Revision ID: o9p0q1r2s3t4
Revises: n8o9p0q1r2s3
Create Date: 2026-02-18

"""
from alembic import op
import sqlalchemy as sa

revision = "o9p0q1r2s3t4"
down_revision = "n8o9p0q1r2s3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='agent_voice_preset'"
    ))
    if result.fetchone() is None:
        op.add_column("tenants", sa.Column("agent_voice_preset", sa.String(50), nullable=True, server_default="marketing_pro"))


def downgrade() -> None:
    op.drop_column("tenants", "agent_voice_preset")
