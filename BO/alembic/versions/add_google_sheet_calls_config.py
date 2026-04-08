"""Add google_sheet_calls_id and google_sheet_calls_name for call outcomes sheet

Revision ID: add_google_sheet_calls
Revises: add_agent_voice_preset
Create Date: 2025-01-01

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_google_sheet_calls'
down_revision = 'o9p0q1r2s3t4'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    # Add google_sheet_calls_id if not exists
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='google_sheet_calls_id'"
    ))
    if result.fetchone() is None:
        op.add_column('tenants', sa.Column('google_sheet_calls_id', sa.String(255), nullable=True))
    # Add google_sheet_calls_name if not exists
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='google_sheet_calls_name'"
    ))
    if result.fetchone() is None:
        op.add_column('tenants', sa.Column('google_sheet_calls_name', sa.String(255), nullable=True))


def downgrade():
    op.drop_column('tenants', 'google_sheet_calls_name')
    op.drop_column('tenants', 'google_sheet_calls_id')
