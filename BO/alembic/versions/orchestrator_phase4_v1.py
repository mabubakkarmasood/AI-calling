"""Phase 4: agent token budgets, escalation logs, usage tracking."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "orchestrator_phase4_v1"
down_revision = "voice_orchestrator_phase3_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "agent_profiles",
        sa.Column("monthly_token_budget", sa.Integer(), nullable=True),
    )

    op.create_table(
        "agent_escalation_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "chat_project_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("chat_conversations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("channel", sa.String(32), server_default="embed", nullable=False),
        sa.Column("from_agent_preset_id", sa.String(50), nullable=False),
        sa.Column("to_agent_preset_id", sa.String(50), nullable=False),
        sa.Column("trigger_message", sa.Text(), nullable=True),
        sa.Column("reason", sa.String(120), nullable=True),
        sa.Column("metadata_json", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_agent_escalation_logs_tenant_id", "agent_escalation_logs", ["tenant_id"])
    op.create_index("ix_agent_escalation_logs_conversation_id", "agent_escalation_logs", ["conversation_id"])
    op.create_index("ix_agent_escalation_logs_created_at", "agent_escalation_logs", ["created_at"])

    op.create_table(
        "agent_usage_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "agent_profile_id",
            UUID(as_uuid=True),
            sa.ForeignKey("agent_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("agent_preset_id", sa.String(50), nullable=False),
        sa.Column("channel", sa.String(32), server_default="embed", nullable=False),
        sa.Column("period_month", sa.String(7), nullable=False),
        sa.Column("tokens_used", sa.Integer(), server_default="0", nullable=False),
        sa.Column("message_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "tenant_id",
            "agent_preset_id",
            "channel",
            "period_month",
            name="uq_agent_usage_monthly",
        ),
    )
    op.create_index("ix_agent_usage_logs_tenant_id", "agent_usage_logs", ["tenant_id"])
    op.create_index("ix_agent_usage_logs_period_month", "agent_usage_logs", ["period_month"])


def downgrade() -> None:
    op.drop_table("agent_usage_logs")
    op.drop_table("agent_escalation_logs")
    op.drop_column("agent_profiles", "monthly_token_budget")
