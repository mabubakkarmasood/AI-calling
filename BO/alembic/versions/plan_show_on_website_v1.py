"""Plan.show_on_website for marketing pricing section.

Revision ID: plan_show_on_website_v1
Revises: website_contact_submissions_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "plan_show_on_website_v1"
down_revision = "website_contact_submissions_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "plans",
        sa.Column("show_on_website", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_plans_show_on_website", "plans", ["show_on_website"])


def downgrade() -> None:
    op.drop_index("ix_plans_show_on_website", table_name="plans")
    op.drop_column("plans", "show_on_website")
