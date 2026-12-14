"""Per-campaign membership state: status, notes, attempts, last call, skip reason."""
from alembic import op
import sqlalchemy as sa

revision = "campaign_lead_state_v1"
down_revision = "campaign_lead_memberships_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaign_leads",
        sa.Column("status", sa.String(length=50), nullable=False, server_default="queued"),
    )
    op.add_column("campaign_leads", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column(
        "campaign_leads",
        sa.Column("call_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("campaign_leads", sa.Column("last_called_at", sa.DateTime(), nullable=True))
    op.add_column(
        "campaign_leads",
        sa.Column("skip_reason", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_campaign_leads_status", "campaign_leads", ["status"])

    op.execute(
        """
        UPDATE campaign_leads cl
        SET
            status = COALESCE(NULLIF(l.status, ''), 'queued'),
            notes = l.notes,
            call_attempts = COALESCE(l.call_attempts, 0),
            last_called_at = l.last_called_at
        FROM leads l
        WHERE cl.lead_id = l.id
        """
    )


def downgrade() -> None:
    op.drop_index("ix_campaign_leads_status", table_name="campaign_leads")
    op.drop_column("campaign_leads", "skip_reason")
    op.drop_column("campaign_leads", "last_called_at")
    op.drop_column("campaign_leads", "call_attempts")
    op.drop_column("campaign_leads", "notes")
    op.drop_column("campaign_leads", "status")
