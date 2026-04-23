"""promo_codes: optional display name separate from code.

Revision ID: add_promo_code_name_v1
Revises: add_billing_periods_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "add_promo_code_name_v1"
down_revision = "add_billing_periods_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("promo_codes", sa.Column("name", sa.String(length=200), nullable=True))


def downgrade():
    op.drop_column("promo_codes", "name")
