"""usage_log_orders: package status (active/suspended) + entitlement_id.

Revision ID: uso_status_v1
Revises: tenant_prod_display_v1
"""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "uso_status_v1"
down_revision = "tenant_prod_display_v1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "usage_log_orders",
        sa.Column("entitlement_id", UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "usage_log_orders",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
    )
    op.add_column(
        "usage_log_orders",
        sa.Column("ended_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_usage_log_orders_entitlement_id", "usage_log_orders", ["entitlement_id"])
    op.create_index("ix_usage_log_orders_tenant_status", "usage_log_orders", ["tenant_id", "status"])

    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, tenant_id, frozen_plan_snapshot, occurred_at "
            "FROM usage_log_orders ORDER BY tenant_id, occurred_at ASC"
        )
    ).fetchall()

    by_tenant: dict = {}
    for row in rows:
        tid = str(row.tenant_id)
        snap = row.frozen_plan_snapshot
        eid = None
        if isinstance(snap, dict) and snap.get("entitlement_id"):
            try:
                eid = str(uuid.UUID(str(snap["entitlement_id"])))
            except (ValueError, TypeError):
                pass
        by_tenant.setdefault(tid, []).append(
            {"id": str(row.id), "entitlement_id": eid, "occurred_at": row.occurred_at}
        )

    for tid, orders in by_tenant.items():
        for i, o in enumerate(orders):
            is_last = i == len(orders) - 1
            status = "active" if is_last else "suspended"
            ended = None if is_last else orders[i + 1]["occurred_at"]
            conn.execute(
                sa.text(
                    "UPDATE usage_log_orders SET entitlement_id = :eid, status = :st, ended_at = :ended "
                    "WHERE id = :id"
                ),
                {"eid": o["entitlement_id"], "st": status, "ended": ended, "id": o["id"]},
            )

    # Align active row with tenant.subscription_entitlement_id when set
    conn.execute(
        sa.text(
            """
            UPDATE usage_log_orders ulo
            SET status = 'suspended', ended_at = COALESCE(ulo.ended_at, NOW())
            FROM tenants t
            WHERE ulo.tenant_id = t.id
              AND t.subscription_entitlement_id IS NOT NULL
              AND ulo.entitlement_id IS NOT NULL
              AND ulo.entitlement_id <> t.subscription_entitlement_id
              AND ulo.status = 'active'
            """
        )
    )
    conn.execute(
        sa.text(
            """
            UPDATE usage_log_orders ulo
            SET status = 'active', ended_at = NULL
            FROM tenants t
            WHERE ulo.tenant_id = t.id
              AND ulo.entitlement_id = t.subscription_entitlement_id
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_usage_log_orders_tenant_status", table_name="usage_log_orders")
    op.drop_index("ix_usage_log_orders_entitlement_id", table_name="usage_log_orders")
    op.drop_column("usage_log_orders", "ended_at")
    op.drop_column("usage_log_orders", "status")
    op.drop_column("usage_log_orders", "entitlement_id")
