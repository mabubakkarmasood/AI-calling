"""Chat analysis full stack: rollups, ML registry, project settings, event geo.

Revision ID: chat_analytics_full_v2
Revises: chat_analytics_events_v1
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "chat_analytics_full_v2"
down_revision = "chat_analytics_events_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_analytics_events", sa.Column("region", sa.String(64), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("city", sa.String(128), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("client_ip", sa.String(64), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("docs_query", sa.Text(), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("refers_recent_product", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("chat_analytics_events", sa.Column("price_min", sa.Float(), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("price_max", sa.Float(), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("query_style", sa.String(32), nullable=True))
    op.add_column("chat_analytics_events", sa.Column("tokens_used", sa.Integer(), nullable=True))

    op.add_column("chat_projects", sa.Column("analytics_hybrid_enabled", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_geo_enabled", sa.Boolean(), server_default="true", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_external_market_enabled", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_retention_days", sa.Integer(), server_default="90", nullable=False))
    op.add_column("chat_projects", sa.Column("analytics_force_rules_only", sa.Boolean(), server_default="false", nullable=False))

    op.create_table(
        "analytics_daily_rollups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("channel", sa.String(20), server_default="all", nullable=False),
        sa.Column("event_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("shop_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("faq_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("chat_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("handoff_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("zero_result_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unique_phones", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unique_sessions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_project_id", "day", "channel", name="uq_analytics_daily_project_day_channel"),
    )
    op.create_index("ix_analytics_daily_rollups_project", "analytics_daily_rollups", ["chat_project_id"])

    op.create_table(
        "analytics_keyword_rollups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("keyword", sa.String(255), nullable=False),
        sa.Column("channel", sa.String(20), server_default="all", nullable=False),
        sa.Column("count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("zero_results", sa.Integer(), server_default="0", nullable=False),
        sa.Column("shop_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("handoff_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("top_product_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_project_id", "day", "keyword", "channel", name="uq_analytics_kw_project_day"),
    )

    op.create_table(
        "analytics_number_rollups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("phone_e164", sa.String(32), nullable=False),
        sa.Column("message_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("shop_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("faq_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("handoff_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("zero_result_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("top_keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("intent_score_rule", sa.Float(), nullable=True),
        sa.Column("intent_score_ml", sa.Float(), nullable=True),
        sa.Column("confidence", sa.String(16), nullable=True),
        sa.Column("country_code", sa.String(8), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_project_id", "phone_e164", name="uq_analytics_number_project_phone"),
    )
    op.create_index("ix_analytics_number_rollups_project", "analytics_number_rollups", ["chat_project_id"])

    op.create_table(
        "analytics_session_rollups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("message_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("shop_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("faq_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("handoff_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("top_keywords", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("intent_score_rule", sa.Float(), nullable=True),
        sa.Column("country_code", sa.String(8), nullable=True),
        sa.Column("region", sa.String(64), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_project_id", "session_id", name="uq_analytics_session_project"),
    )

    op.create_table(
        "analytics_geo_rollups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("country_code", sa.String(8), server_default="", nullable=False),
        sa.Column("region", sa.String(64), server_default="", nullable=False),
        sa.Column("keyword", sa.String(255), nullable=True),
        sa.Column("event_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unique_phones", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_project_id", "country_code", "region", "keyword", name="uq_analytics_geo_project_region_kw"),
    )

    op.create_table(
        "chat_ml_models",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("chat_project_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(32), server_default="shadow", nullable=False),
        sa.Column("model_type", sa.String(32), server_default="lightgbm_intent", nullable=False),
        sa.Column("model_path", sa.Text(), nullable=True),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("feature_count", sa.Integer(), nullable=True),
        sa.Column("training_rows", sa.Integer(), nullable=True),
        sa.Column("promoted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chat_project_id"], ["chat_projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_ml_models_project", "chat_ml_models", ["chat_project_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_ml_models_project", table_name="chat_ml_models")
    op.drop_table("chat_ml_models")
    op.drop_table("analytics_geo_rollups")
    op.drop_table("analytics_session_rollups")
    op.drop_index("ix_analytics_number_rollups_project", table_name="analytics_number_rollups")
    op.drop_table("analytics_number_rollups")
    op.drop_table("analytics_keyword_rollups")
    op.drop_index("ix_analytics_daily_rollups_project", table_name="analytics_daily_rollups")
    op.drop_table("analytics_daily_rollups")
    op.drop_column("chat_projects", "analytics_force_rules_only")
    op.drop_column("chat_projects", "analytics_retention_days")
    op.drop_column("chat_projects", "analytics_external_market_enabled")
    op.drop_column("chat_projects", "analytics_geo_enabled")
    op.drop_column("chat_projects", "analytics_hybrid_enabled")
    op.drop_column("chat_analytics_events", "tokens_used")
    op.drop_column("chat_analytics_events", "query_style")
    op.drop_column("chat_analytics_events", "price_max")
    op.drop_column("chat_analytics_events", "price_min")
    op.drop_column("chat_analytics_events", "refers_recent_product")
    op.drop_column("chat_analytics_events", "docs_query")
    op.drop_column("chat_analytics_events", "client_ip")
    op.drop_column("chat_analytics_events", "city")
    op.drop_column("chat_analytics_events", "region")
