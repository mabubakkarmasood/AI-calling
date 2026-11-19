"""Add live_agent_available toggle on chat projects."""
from alembic import op
import sqlalchemy as sa

revision = "chat_live_agent_available_v1"
down_revision = "tenant_smtp_security_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_projects",
        sa.Column(
            "live_agent_available",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_projects", "live_agent_available")
