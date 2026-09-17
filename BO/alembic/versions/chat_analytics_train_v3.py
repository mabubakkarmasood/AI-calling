"""LightGBM train schedule fields on chat_projects.

Revision ID: chat_analytics_train_v3
Revises: chat_analytics_full_v2
"""
import sqlalchemy as sa
from alembic import op

revision = "chat_analytics_train_v3"
down_revision = "chat_analytics_full_v2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_projects", sa.Column("analytics_train_schedule", sa.String(16), server_default="daily", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_train_time", sa.String(8), server_default="02:00", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_train_timezone", sa.String(64), server_default="UTC", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_last_train_started_at", sa.DateTime(), nullable=True))
    op.add_column("chat_projects", sa.Column("analytics_last_train_finished_at", sa.DateTime(), nullable=True))
    op.add_column("chat_projects", sa.Column("analytics_last_train_status", sa.String(32), nullable=True))
    op.add_column("chat_projects", sa.Column("analytics_last_train_message", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_projects", "analytics_last_train_message")
    op.drop_column("chat_projects", "analytics_last_train_status")
    op.drop_column("chat_projects", "analytics_last_train_finished_at")
    op.drop_column("chat_projects", "analytics_last_train_started_at")
    op.drop_column("chat_projects", "analytics_train_timezone")
    op.drop_column("chat_projects", "analytics_train_time")
    op.drop_column("chat_projects", "analytics_train_schedule")
