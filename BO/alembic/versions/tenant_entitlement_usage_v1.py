"""tenant_entitlement_usage — usage counters per subscription entitlement (3-month blocks)."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "tenant_ent_usage_v1"
down_revision = "tu_feat_counts_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_entitlement_usage",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entitlement_id", UUID(as_uuid=True), nullable=False),
        sa.Column("calls_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("documents_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "feature_usage_counts",
            JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("period_started_at", sa.DateTime(), nullable=True),
        sa.Column("period_ends_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "entitlement_id", name="uq_tenant_entitlement_usage"),
    )
    op.create_index("ix_tenant_entitlement_usage_tenant_id", "tenant_entitlement_usage", ["tenant_id"])
    op.create_index("ix_tenant_entitlement_usage_entitlement_id", "tenant_entitlement_usage", ["entitlement_id"])


def downgrade() -> None:
    op.drop_index("ix_tenant_entitlement_usage_entitlement_id", table_name="tenant_entitlement_usage")
    op.drop_index("ix_tenant_entitlement_usage_tenant_id", table_name="tenant_entitlement_usage")
    op.drop_table("tenant_entitlement_usage")
