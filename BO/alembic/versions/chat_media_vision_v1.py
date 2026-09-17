"""Chat message media metadata + catalog product image vision index."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "chat_media_vision_v1"
down_revision = "whatsapp_media_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("media_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column("image_vision_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("products", "image_vision_metadata")
    op.drop_column("chat_messages", "media_metadata")
