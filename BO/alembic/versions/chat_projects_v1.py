"""Add chat_projects table and scope chat KB documents per project.

Revision ID: chat_projects_v1
Revises: rm_legacy_plans_v1
"""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "chat_projects_v1"
down_revision = "rm_legacy_plans_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_projects",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", UUID(as_uuid=True), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("company_description", sa.Text(), nullable=True),
        sa.Column("agent_name", sa.String(100), nullable=False, server_default="Support"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("embed_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("embed_color", sa.String(20), nullable=True),
        sa.Column("embed_template", sa.String(50), nullable=True),
        sa.Column("agent_system_prompt", sa.Text(), nullable=True),
        sa.Column("agent_voice_preset", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_chat_projects_tenant_id", "chat_projects", ["tenant_id"])

    op.add_column(
        "documents",
        sa.Column("chat_project_id", UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_documents_chat_project_id",
        "documents",
        "chat_projects",
        ["chat_project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_documents_chat_project_id", "documents", ["chat_project_id"])

    conn = op.get_bind()
    tenants = conn.execute(
        sa.text(
            """
            SELECT DISTINCT t.id, t.name, t.company_description, t.embed_agent_name,
                   t.embed_enabled, t.embed_color, t.embed_template, t.agent_system_prompt,
                   t.agent_voice_preset
            FROM tenants t
            LEFT JOIN documents d ON d.tenant_id = t.id AND d.knowledge_base_type = 'chat_support'
            WHERE t.embed_enabled = true OR d.id IS NOT NULL
            """
        )
    ).fetchall()

    for row in tenants:
        project_id = uuid.uuid4()
        agent_name = (row.embed_agent_name or "Support")[:100]
        conn.execute(
            sa.text(
                """
                INSERT INTO chat_projects (
                    id, tenant_id, company_name, company_description, agent_name, status,
                    embed_enabled, embed_color, embed_template, agent_system_prompt,
                    agent_voice_preset, created_at, updated_at
                ) VALUES (
                    :id, :tenant_id, :company_name, :company_description, :agent_name, 'active',
                    :embed_enabled, :embed_color, :embed_template, :agent_system_prompt,
                    :agent_voice_preset, NOW(), NOW()
                )
                """
            ),
            {
                "id": project_id,
                "tenant_id": row.id,
                "company_name": (row.name or "Default Chat")[:255],
                "company_description": row.company_description,
                "agent_name": agent_name,
                "embed_enabled": bool(row.embed_enabled) if row.embed_enabled is not None else True,
                "embed_color": row.embed_color or "#6366f1",
                "embed_template": row.embed_template or "template_1",
                "agent_system_prompt": row.agent_system_prompt,
                "agent_voice_preset": row.agent_voice_preset or "customer_support",
            },
        )
        conn.execute(
            sa.text(
                """
                UPDATE documents
                SET chat_project_id = :project_id
                WHERE tenant_id = :tenant_id AND knowledge_base_type = 'chat_support'
                  AND chat_project_id IS NULL
                """
            ),
            {"project_id": project_id, "tenant_id": row.id},
        )


def downgrade() -> None:
    op.drop_constraint("fk_documents_chat_project_id", "documents", type_="foreignkey")
    op.drop_index("ix_documents_chat_project_id", table_name="documents")
    op.drop_column("documents", "chat_project_id")
    op.drop_index("ix_chat_projects_tenant_id", table_name="chat_projects")
    op.drop_table("chat_projects")
