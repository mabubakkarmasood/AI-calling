"""Add smtp_security for tenant SMTP (ssl / starttls / auto)."""
from alembic import op
import sqlalchemy as sa

revision = "tenant_smtp_security_v1"
down_revision = "chat_appointments_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    result = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name='tenants' AND column_name='smtp_security'"
        )
    )
    if result.fetchone() is None:
        op.add_column(
            "tenants",
            sa.Column("smtp_security", sa.String(20), nullable=True, server_default="auto"),
        )


def downgrade() -> None:
    try:
        op.drop_column("tenants", "smtp_security")
    except Exception:
        pass
