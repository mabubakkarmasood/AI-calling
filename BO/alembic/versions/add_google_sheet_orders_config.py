"""Add google_sheet_orders_id and google_sheet_orders_name for ecommerce orders sheet

Revision ID: add_google_sheet_orders
Revises: add_google_sheet_calls
Create Date: 2025-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'add_google_sheet_orders'
down_revision = 'add_google_sheet_calls'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='google_sheet_orders_id'"
    ))
    if result.fetchone() is None:
        op.add_column('tenants', sa.Column('google_sheet_orders_id', sa.String(255), nullable=True))
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='google_sheet_orders_name'"
    ))
    if result.fetchone() is None:
        op.add_column('tenants', sa.Column('google_sheet_orders_name', sa.String(255), nullable=True))
    # Customer Support embed widget settings
    for col in ['embed_color', 'embed_template', 'embed_agent_name']:
        result = conn.execute(sa.text(
            f"SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='{col}'"
        ))
        if result.fetchone() is None:
            op.add_column('tenants', sa.Column(col, sa.String(255), nullable=True))


def downgrade():
    op.drop_column('tenants', 'embed_agent_name')
    op.drop_column('tenants', 'embed_template')
    op.drop_column('tenants', 'embed_color')
    op.drop_column('tenants', 'google_sheet_orders_name')
    op.drop_column('tenants', 'google_sheet_orders_id')
