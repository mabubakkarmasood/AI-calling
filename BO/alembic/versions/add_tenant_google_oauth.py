"""add tenant-specific google oauth credentials

Revision ID: h2i3j4k5l6m7
Revises: f9a4b6c7d803
Create Date: 2026-02-12

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "h2i3j4k5l6m7"
down_revision = "f9a4b6c7d803"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("google_client_id", sa.String(500), nullable=True))
    op.add_column("tenants", sa.Column("google_client_secret_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tenants", "google_client_secret_encrypted")
    op.drop_column("tenants", "google_client_id")
