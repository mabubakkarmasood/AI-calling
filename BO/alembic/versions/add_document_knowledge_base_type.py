"""Add knowledge_base_type to documents (calling | chat_support)

Revision ID: add_doc_kb_type
Revises: add_google_sheet_orders
Create Date: 2025-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'add_doc_kb_type'
down_revision = 'add_google_sheet_orders'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='documents' AND column_name='knowledge_base_type'"
    ))
    if result.fetchone() is None:
        op.add_column('documents', sa.Column('knowledge_base_type', sa.String(50), nullable=True, server_default='calling'))


def downgrade():
    op.drop_column('documents', 'knowledge_base_type')
