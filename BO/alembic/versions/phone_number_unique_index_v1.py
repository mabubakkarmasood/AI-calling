"""Drop duplicate phone_numbers unique constraint (unique index remains).

Revision ID: phone_number_unique_index_v1
Revises: 28b41a4e97e8

Safe on live DB: only removes redundant UNIQUE CONSTRAINT if present.
Uniqueness is kept via ix_phone_numbers_phone_number (unique index).
"""
from alembic import op

revision = "phone_number_unique_index_v1"
down_revision = "28b41a4e97e8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Alembic op.drop_constraint() has no if_exists on all versions; use PostgreSQL IF EXISTS.
    op.execute(
        "ALTER TABLE phone_numbers "
        "DROP CONSTRAINT IF EXISTS phone_numbers_phone_number_key"
    )


def downgrade() -> None:
    # Re-add named constraint only when missing (index may already enforce uniqueness).
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'phone_numbers_phone_number_key'
            ) THEN
                ALTER TABLE phone_numbers
                ADD CONSTRAINT phone_numbers_phone_number_key UNIQUE (phone_number);
            END IF;
        END $$;
        """
    )
