"""Website contact form submissions.

Revision ID: website_contact_submissions_v1
Revises: chat_media_vision_v1
"""
import sqlalchemy as sa
from alembic import op

revision = "website_contact_submissions_v1"
down_revision = "chat_media_vision_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "website_contact_submissions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("company", sa.String(200), nullable=True),
        sa.Column("topic", sa.String(32), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("source_path", sa.String(255), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_website_contact_submissions_email",
        "website_contact_submissions",
        ["email"],
    )
    op.create_index(
        "ix_website_contact_submissions_topic",
        "website_contact_submissions",
        ["topic"],
    )
    op.create_index(
        "ix_website_contact_submissions_status",
        "website_contact_submissions",
        ["status"],
    )
    op.create_index(
        "ix_website_contact_submissions_created_at",
        "website_contact_submissions",
        ["created_at"],
    )
    op.create_index(
        "ix_website_contact_created_status",
        "website_contact_submissions",
        ["created_at", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_website_contact_created_status", table_name="website_contact_submissions")
    op.drop_index("ix_website_contact_submissions_created_at", table_name="website_contact_submissions")
    op.drop_index("ix_website_contact_submissions_status", table_name="website_contact_submissions")
    op.drop_index("ix_website_contact_submissions_topic", table_name="website_contact_submissions")
    op.drop_index("ix_website_contact_submissions_email", table_name="website_contact_submissions")
    op.drop_table("website_contact_submissions")
