"""Chat project appointments settings and bookings table."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "chat_appointments_v1"
down_revision = "chat_kb_profile_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_projects",
        sa.Column("appointment_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("chat_projects", sa.Column("appointment_provider", sa.String(length=32), nullable=True))
    op.add_column(
        "chat_projects",
        sa.Column("appointment_timezone", sa.String(length=64), nullable=False, server_default="UTC"),
    )
    op.add_column(
        "chat_projects",
        sa.Column("appointment_duration_minutes", sa.Integer(), nullable=False, server_default="30"),
    )
    op.add_column("chat_projects", sa.Column("appointment_config_encrypted", sa.Text(), nullable=True))

    op.create_table(
        "chat_appointments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chat_project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("guest_name", sa.String(length=255), nullable=True),
        sa.Column("guest_company", sa.String(length=255), nullable=True),
        sa.Column("guest_phone", sa.String(length=64), nullable=True),
        sa.Column("guest_email", sa.String(length=255), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("start_at", sa.DateTime(), nullable=True),
        sa.Column("end_at", sa.DateTime(), nullable=True),
        sa.Column("confirmation_token", sa.String(length=64), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("external_provider", sa.String(length=32), nullable=True),
        sa.Column("external_event_id", sa.String(length=255), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_appointments_tenant_id", "chat_appointments", ["tenant_id"])
    op.create_index("ix_chat_appointments_chat_project_id", "chat_appointments", ["chat_project_id"])
    op.create_index("ix_chat_appointments_conversation_id", "chat_appointments", ["conversation_id"])
    op.create_index("ix_chat_appointments_confirmation_token", "chat_appointments", ["confirmation_token"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_chat_appointments_confirmation_token", table_name="chat_appointments")
    op.drop_index("ix_chat_appointments_conversation_id", table_name="chat_appointments")
    op.drop_index("ix_chat_appointments_chat_project_id", table_name="chat_appointments")
    op.drop_index("ix_chat_appointments_tenant_id", table_name="chat_appointments")
    op.drop_table("chat_appointments")
    op.drop_column("chat_projects", "appointment_config_encrypted")
    op.drop_column("chat_projects", "appointment_duration_minutes")
    op.drop_column("chat_projects", "appointment_timezone")
    op.drop_column("chat_projects", "appointment_provider")
    op.drop_column("chat_projects", "appointment_enabled")
