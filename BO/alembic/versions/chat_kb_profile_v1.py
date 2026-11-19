"""Chat project KB profile (LLM digest per project)."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "chat_kb_profile_v1"
down_revision = "phone_number_unique_index_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_projects",
        sa.Column("kb_profile_markdown", sa.Text(), nullable=True),
    )
    op.add_column(
        "chat_projects",
        sa.Column("kb_profile_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "chat_projects",
        sa.Column("kb_profile_updated_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_projects", "kb_profile_updated_at")
    op.drop_column("chat_projects", "kb_profile_json")
    op.drop_column("chat_projects", "kb_profile_markdown")
