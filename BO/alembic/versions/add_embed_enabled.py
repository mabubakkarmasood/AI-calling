"""Add embed_enabled to tenants (toggle chat support independently of calling)

Revision ID: add_embed_enabled
Revises: add_doc_kb_type
Create Date: 2025-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'add_embed_enabled'
down_revision = 'add_doc_kb_type'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='embed_enabled'"
    ))
    if result.fetchone() is None:
        op.add_column('tenants', sa.Column('embed_enabled', sa.Boolean(), nullable=True, server_default='false'))


def downgrade():
    op.drop_column('tenants', 'embed_enabled')
