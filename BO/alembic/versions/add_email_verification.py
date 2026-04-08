"""add email verification system

Revision ID: n8o9p0q1r2s3
Revises: m7n8o9p0q1r2
Create Date: 2026-02-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "n8o9p0q1r2s3"
down_revision = "m7n8o9p0q1r2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()
    
    # Create email_verifications table if it doesn't exist
    if "email_verifications" not in tables:
        op.create_table(
            "email_verifications",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("email", sa.String(255), nullable=False),
            sa.Column("code", sa.String(6), nullable=False),
            sa.Column("verified", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("verified_at", sa.DateTime(), nullable=True),
        )
        
        # Create index on email
        op.create_index("ix_email_verifications_email", "email_verifications", ["email"])
    
    # Add email_verified column to users table if it doesn't exist
    if "users" in tables:
        columns = [col["name"] for col in inspector.get_columns("users")]
        if "email_verified" not in columns:
            op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default="false"))


def downgrade() -> None:
    op.drop_index("ix_email_verifications_email", table_name="email_verifications")
    op.drop_table("email_verifications")
    op.drop_column("users", "email_verified")
