"""WhatsApp inbound image + voice note flags on chat_projects."""
import sqlalchemy as sa
from alembic import op

revision = "whatsapp_media_v1"
down_revision = "orchestrator_phase4_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_projects",
        sa.Column("whatsapp_image_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "chat_projects",
        sa.Column("whatsapp_voice_in_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("chat_projects", "whatsapp_voice_in_enabled")
    op.drop_column("chat_projects", "whatsapp_image_enabled")
