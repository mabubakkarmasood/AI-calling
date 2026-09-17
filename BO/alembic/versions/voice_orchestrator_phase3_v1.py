"""Phase 3: campaign agent preset + voice routing logs."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "voice_orchestrator_phase3_v1"
down_revision = "chat_orchestrator_phase2_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("agent_voice_preset", sa.String(50), nullable=True),
    )
    op.create_index("ix_campaigns_agent_voice_preset", "campaigns", ["agent_voice_preset"])

    op.create_table(
        "voice_routing_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("call_id", UUID(as_uuid=True), sa.ForeignKey("calls.id", ondelete="CASCADE"), nullable=True),
        sa.Column("campaign_id", UUID(as_uuid=True), sa.ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", UUID(as_uuid=True), sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel", sa.String(32), server_default="outbound_voice", nullable=False),
        sa.Column("call_type", sa.String(50), nullable=True),
        sa.Column("agent_preset_id", sa.String(50), nullable=False),
        sa.Column(
            "agent_profile_id",
            UUID(as_uuid=True),
            sa.ForeignKey("agent_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reason", sa.String(120), nullable=True),
        sa.Column("routing_payload", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_voice_routing_logs_tenant_id", "voice_routing_logs", ["tenant_id"])
    op.create_index("ix_voice_routing_logs_call_id", "voice_routing_logs", ["call_id"])
    op.create_index("ix_voice_routing_logs_agent_preset_id", "voice_routing_logs", ["agent_preset_id"])
    op.create_index("ix_voice_routing_logs_created_at", "voice_routing_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("voice_routing_logs")
    op.drop_index("ix_campaigns_agent_voice_preset", table_name="campaigns")
    op.drop_column("campaigns", "agent_voice_preset")
