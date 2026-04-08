"""add lists feature

Revision ID: f9a4b6c7d803
Revises: e8f3a5b6c902
Create Date: 2026-02-12

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision = "f9a4b6c7d803"
down_revision = "e8f3a5b6c902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = inspect(conn)
    existing_tables = inspector.get_table_names()
    
    # Create lists table (if not exists)
    if "lists" not in existing_tables:
        op.create_table(
            "lists",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        )
        op.create_index("ix_lists_tenant_id", "lists", ["tenant_id"])

    # Create lead_list_associations table (many-to-many) if not exists
    if "lead_list_associations" not in existing_tables:
        op.create_table(
            "lead_list_associations",
            sa.Column("list_id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("lead_id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.ForeignKeyConstraint(["list_id"], ["lists.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["lead_id"], ["leads.id"], ondelete="CASCADE"),
        )

    # Add list_id to campaigns table (if column doesn't exist)
    campaigns_columns = [col["name"] for col in inspector.get_columns("campaigns")]
    if "list_id" not in campaigns_columns:
        op.add_column("campaigns", sa.Column("list_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_index("ix_campaigns_list_id", "campaigns", ["list_id"])
        op.create_foreign_key(
            "fk_campaigns_list_id",
            "campaigns",
            "lists",
            ["list_id"],
            ["id"],
            ondelete="SET NULL",
        )
    else:
        # Column exists, but check if index and foreign key exist
        existing_indexes = [idx["name"] for idx in inspector.get_indexes("campaigns")]
        if "ix_campaigns_list_id" not in existing_indexes:
            op.create_index("ix_campaigns_list_id", "campaigns", ["list_id"])
        
        existing_fks = [fk["name"] for fk in inspector.get_foreign_keys("campaigns")]
        if "fk_campaigns_list_id" not in existing_fks:
            op.create_foreign_key(
                "fk_campaigns_list_id",
                "campaigns",
                "lists",
                ["list_id"],
                ["id"],
                ondelete="SET NULL",
            )


def downgrade() -> None:
    op.drop_constraint("fk_campaigns_list_id", "campaigns", type_="foreignkey")
    op.drop_index("ix_campaigns_list_id", table_name="campaigns")
    op.drop_column("campaigns", "list_id")
    op.drop_table("lead_list_associations")
    op.drop_index("ix_lists_tenant_id", table_name="lists")
    op.drop_table("lists")
