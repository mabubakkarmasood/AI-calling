"""Billing periods table for configurable renewal lengths (3/9/12 default seed).

Revision ID: add_billing_periods_v1
Revises: pkg_promo_period_disc_v1
"""
import uuid
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID as PGUUID

revision = "add_billing_periods_v1"
down_revision = "pkg_promo_period_disc_v1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "billing_periods",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column("months", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("months", name="uq_billing_periods_months"),
    )

    billing_periods = sa.table(
        "billing_periods",
        sa.column("id", PGUUID(as_uuid=True)),
        sa.column("months", sa.Integer),
        sa.column("label", sa.String),
        sa.column("sort_order", sa.Integer),
        sa.column("is_active", sa.Boolean),
        sa.column("created_at", sa.DateTime),
        sa.column("updated_at", sa.DateTime),
    )
    now = datetime.utcnow()
    op.bulk_insert(
        billing_periods,
        [
            {
                "id": uuid.uuid4(),
                "months": 3,
                "label": "3 months",
                "sort_order": 10,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "months": 9,
                "label": "9 months",
                "sort_order": 20,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "months": 12,
                "label": "12 months",
                "sort_order": 30,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade():
    op.drop_table("billing_periods")
