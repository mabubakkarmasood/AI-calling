"""Product projects, catalog scoping, chat linking, per-project WhatsApp.

Revision ID: product_projects_v1
Revises: chat_projects_v1
"""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "product_projects_v1"
down_revision = "chat_projects_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_projects",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("ai_order_taking_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("google_sheet_orders_id", sa.String(255), nullable=True),
        sa.Column("google_sheet_orders_name", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_product_projects_tenant_id", "product_projects", ["tenant_id"])

    op.add_column("products", sa.Column("product_project_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_products_product_project_id",
        "products",
        "product_projects",
        ["product_project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_products_product_project_id", "products", ["product_project_id"])

    op.add_column("documents", sa.Column("product_project_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_documents_product_project_id",
        "documents",
        "product_projects",
        ["product_project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_documents_product_project_id", "documents", ["product_project_id"])

    op.add_column("chat_projects", sa.Column("product_project_id", UUID(as_uuid=True), nullable=True))
    op.add_column(
        "chat_projects",
        sa.Column("use_products_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column("chat_projects", sa.Column("whatsapp_phone_number_id", sa.String(255), nullable=True))
    op.add_column("chat_projects", sa.Column("whatsapp_access_token_encrypted", sa.Text(), nullable=True))
    op.add_column("chat_projects", sa.Column("whatsapp_business_account_id", sa.String(255), nullable=True))
    op.add_column(
        "chat_projects",
        sa.Column("whatsapp_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_foreign_key(
        "fk_chat_projects_product_project_id",
        "chat_projects",
        "product_projects",
        ["product_project_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_chat_projects_product_project_id", "chat_projects", ["product_project_id"])

    conn = op.get_bind()
    tenant_rows = conn.execute(
        sa.text(
            """
            SELECT DISTINCT t.id, t.name, t.google_sheet_orders_id, t.google_sheet_orders_name
            FROM tenants t
            LEFT JOIN products p ON p.tenant_id = t.id
            WHERE p.id IS NOT NULL
            """
        )
    ).fetchall()

    for row in tenant_rows:
        catalog_id = uuid.uuid4()
        conn.execute(
            sa.text(
                """
                INSERT INTO product_projects (
                    id, tenant_id, name, description, status, ai_order_taking_enabled,
                    google_sheet_orders_id, google_sheet_orders_name, created_at, updated_at
                ) VALUES (
                    :id, :tenant_id, :name, NULL, 'active', false,
                    :sheet_id, :sheet_name, NOW(), NOW()
                )
                """
            ),
            {
                "id": catalog_id,
                "tenant_id": row.id,
                "name": f"{row.name or 'Default'} Catalog",
                "sheet_id": row.google_sheet_orders_id,
                "sheet_name": row.google_sheet_orders_name or "Orders",
            },
        )
        conn.execute(
            sa.text(
                """
                UPDATE products SET product_project_id = :catalog_id
                WHERE tenant_id = :tenant_id AND product_project_id IS NULL
                """
            ),
            {"catalog_id": catalog_id, "tenant_id": row.id},
        )

    wa_tenants = conn.execute(
        sa.text(
            """
            SELECT t.id, t.whatsapp_phone_number_id, t.whatsapp_access_token_encrypted,
                   t.whatsapp_business_account_id, t.whatsapp_enabled
            FROM tenants t
            WHERE t.whatsapp_phone_number_id IS NOT NULL OR t.whatsapp_enabled = true
            """
        )
    ).fetchall()
    for row in wa_tenants:
        conn.execute(
            sa.text(
                """
                UPDATE chat_projects SET
                    whatsapp_phone_number_id = :pn,
                    whatsapp_access_token_encrypted = :tok,
                    whatsapp_business_account_id = :ba,
                    whatsapp_enabled = :en
                WHERE tenant_id = :tenant_id
                  AND whatsapp_phone_number_id IS NULL
                """
            ),
            {
                "tenant_id": row.id,
                "pn": row.whatsapp_phone_number_id,
                "tok": row.whatsapp_access_token_encrypted,
                "ba": row.whatsapp_business_account_id,
                "en": bool(row.whatsapp_enabled),
            },
        )


def downgrade() -> None:
    op.drop_constraint("fk_chat_projects_product_project_id", "chat_projects", type_="foreignkey")
    op.drop_index("ix_chat_projects_product_project_id", table_name="chat_projects")
    op.drop_column("chat_projects", "whatsapp_enabled")
    op.drop_column("chat_projects", "whatsapp_business_account_id")
    op.drop_column("chat_projects", "whatsapp_access_token_encrypted")
    op.drop_column("chat_projects", "whatsapp_phone_number_id")
    op.drop_column("chat_projects", "use_products_enabled")
    op.drop_column("chat_projects", "product_project_id")

    op.drop_constraint("fk_documents_product_project_id", "documents", type_="foreignkey")
    op.drop_index("ix_documents_product_project_id", table_name="documents")
    op.drop_column("documents", "product_project_id")

    op.drop_constraint("fk_products_product_project_id", "products", type_="foreignkey")
    op.drop_index("ix_products_product_project_id", table_name="products")
    op.drop_column("products", "product_project_id")

    op.drop_index("ix_product_projects_tenant_id", table_name="product_projects")
    op.drop_table("product_projects")
