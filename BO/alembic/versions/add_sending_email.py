"""Add sending_email to tenants (email address to send from)

Revision ID: add_sending_email
Revises: add_embed_enabled
Create Date: 2025-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'add_sending_email'
down_revision = 'add_embed_enabled'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='sending_email'"
    ))
    if result.fetchone() is None:
        op.add_column('tenants', sa.Column('sending_email', sa.String(255), nullable=True))


def downgrade():
    op.drop_column('tenants', 'sending_email')
