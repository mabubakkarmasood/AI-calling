"""Add tenant email provider (SMTP, SendGrid, Brevo) for bulk email

Revision ID: add_tenant_email_provider
Revises: add_sending_email
Create Date: 2025-01-01

"""
from alembic import op
import sqlalchemy as sa


revision = 'add_tenant_email_provider'
down_revision = 'add_sending_email'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    for col, col_type in [
        ("email_provider", sa.String(20)),
        ("smtp_host", sa.String(255)),
        ("smtp_port", sa.Integer()),
        ("smtp_user", sa.String(255)),
        ("smtp_password_encrypted", sa.Text()),
        ("sendgrid_api_key_encrypted", sa.Text()),
    ]:
        result = conn.execute(sa.text(
            f"SELECT 1 FROM information_schema.columns WHERE table_name='tenants' AND column_name='{col}'"
        ))
        if result.fetchone() is None:
            op.add_column('tenants', sa.Column(col, col_type, nullable=True))


def downgrade():
    for col in ["email_provider", "smtp_host", "smtp_port", "smtp_user", "smtp_password_encrypted", "sendgrid_api_key_encrypted"]:
        try:
            op.drop_column('tenants', col)
        except Exception:
            pass
