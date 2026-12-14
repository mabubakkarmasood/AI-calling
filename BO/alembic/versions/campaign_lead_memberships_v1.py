"""Lead-campaign many-to-many membership (list assign without stealing roster)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "campaign_lead_memberships_v1"
down_revision = "inbound_hot_transfer_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaign_leads",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("campaign_id", UUID(as_uuid=True), sa.ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lead_id", UUID(as_uuid=True), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("campaign_id", "lead_id", name="uq_campaign_leads_campaign_lead"),
    )
    op.create_index("ix_campaign_leads_tenant_id", "campaign_leads", ["tenant_id"])
    op.create_index("ix_campaign_leads_campaign_id", "campaign_leads", ["campaign_id"])
    op.create_index("ix_campaign_leads_lead_id", "campaign_leads", ["lead_id"])

    op.execute(
        """
        INSERT INTO campaign_leads (id, tenant_id, campaign_id, lead_id, assigned_at)
        SELECT gen_random_uuid(), tenant_id, campaign_id, id, COALESCE(updated_at, created_at, now())
        FROM leads
        WHERE campaign_id IS NOT NULL
        ON CONFLICT ON CONSTRAINT uq_campaign_leads_campaign_lead DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("ix_campaign_leads_lead_id", table_name="campaign_leads")
    op.drop_index("ix_campaign_leads_campaign_id", table_name="campaign_leads")
    op.drop_index("ix_campaign_leads_tenant_id", table_name="campaign_leads")
    op.drop_table("campaign_leads")