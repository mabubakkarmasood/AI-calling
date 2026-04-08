"""add performance indexes for high concurrency

Revision ID: j4k5l6m7n8o9
Revises: i3j4k5l6m7n8
Create Date: 2026-02-12

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "j4k5l6m7n8o9"
down_revision = "i3j4k5l6m7n8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add composite indexes for frequently queried combinations
    # Leads: tenant_id + status (for campaign queries)
    op.create_index(
        "ix_leads_tenant_status",
        "leads",
        ["tenant_id", "status"],
        unique=False,
    )
    
    # Leads: tenant_id + integration_source (for filtering)
    op.create_index(
        "ix_leads_tenant_source",
        "leads",
        ["tenant_id", "integration_source"],
        unique=False,
    )
    
    # Calls: tenant_id + status (for call history queries)
    op.create_index(
        "ix_calls_tenant_status",
        "calls",
        ["tenant_id", "status"],
        unique=False,
    )
    
    # Calls: tenant_id + created_at (for time-based queries)
    op.create_index(
        "ix_calls_tenant_created",
        "calls",
        ["tenant_id", "created_at"],
        unique=False,
    )
    
    # Campaigns: tenant_id + status (for active campaign queries)
    op.create_index(
        "ix_campaigns_tenant_status",
        "campaigns",
        ["tenant_id", "status"],
        unique=False,
    )
    
    # Integration activities: tenant_id + created_at (for analytics)
    op.create_index(
        "ix_integration_activities_tenant_created",
        "integration_activities",
        ["tenant_id", "created_at"],
        unique=False,
    )
    
    # Integration activities: tenant_id + integration (for filtering)
    op.create_index(
        "ix_integration_activities_tenant_integration",
        "integration_activities",
        ["tenant_id", "integration"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_integration_activities_tenant_integration", table_name="integration_activities")
    op.drop_index("ix_integration_activities_tenant_created", table_name="integration_activities")
    op.drop_index("ix_campaigns_tenant_status", table_name="campaigns")
    op.drop_index("ix_calls_tenant_created", table_name="calls")
    op.drop_index("ix_calls_tenant_status", table_name="calls")
    op.drop_index("ix_leads_tenant_source", table_name="leads")
    op.drop_index("ix_leads_tenant_status", table_name="leads")
