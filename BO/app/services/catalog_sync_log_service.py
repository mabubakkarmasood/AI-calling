"""Persist and query catalog sync audit logs."""
from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.catalog_sync_log import CatalogSyncLog
from app.models.product_project import ProductProject

_MAX_LOGS_PER_CATALOG = 100


def record_catalog_sync_log(
    db: Session,
    project: ProductProject,
    meta: dict[str, Any],
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> CatalogSyncLog:
    errors = meta.get("errors") or []
    failed = int(meta.get("failed") or 0)
    row = CatalogSyncLog(
        id=uuid.uuid4(),
        tenant_id=project.tenant_id,
        product_project_id=project.id,
        mode=str(meta.get("mode") or "unknown"),
        created_count=int(meta.get("created") or 0),
        updated_count=int(meta.get("updated") or 0),
        deactivated_count=(
            int(meta["deactivated"]) if meta.get("deactivated") is not None else None
        ),
        failed_count=failed,
        active_products=int(meta.get("active_products") or 0),
        errors_json=json.dumps(errors[:20], ensure_ascii=True) if errors else None,
        client_ip=(client_ip or "")[:64] or None,
        user_agent=(user_agent or "")[:512] or None,
        ok=failed == 0,
        target_slot=(str(meta.get("target_slot"))[:2] if meta.get("target_slot") else None),
        duration_ms=int(meta["duration_ms"]) if meta.get("duration_ms") is not None else None,
    )
    db.add(row)
    db.flush()

    _prune_old_logs(db, project.id)
    return row


def _prune_old_logs(db: Session, catalog_id) -> None:
    ids = (
        db.query(CatalogSyncLog.id)
        .filter(CatalogSyncLog.product_project_id == catalog_id)
        .order_by(CatalogSyncLog.created_at.desc())
        .offset(_MAX_LOGS_PER_CATALOG)
        .all()
    )
    if not ids:
        return
    stale = [r[0] for r in ids]
    db.query(CatalogSyncLog).filter(CatalogSyncLog.id.in_(stale)).delete(synchronize_session=False)


def list_catalog_sync_logs(
    db: Session,
    catalog_id,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    rows = (
        db.query(CatalogSyncLog)
        .filter(CatalogSyncLog.product_project_id == catalog_id)
        .order_by(CatalogSyncLog.created_at.desc())
        .limit(min(limit, 50))
        .all()
    )
    out: list[dict[str, Any]] = []
    for row in rows:
        errors: list[str] = []
        if row.errors_json:
            try:
                parsed = json.loads(row.errors_json)
                if isinstance(parsed, list):
                    errors = [str(e) for e in parsed[:10]]
            except json.JSONDecodeError:
                pass
        out.append(
            {
                "id": str(row.id),
                "mode": row.mode,
                "created_count": row.created_count,
                "updated_count": row.updated_count,
                "deactivated_count": row.deactivated_count,
                "failed_count": row.failed_count,
                "active_products": row.active_products,
                "ok": bool(row.ok),
                "errors": errors,
                "client_ip": row.client_ip,
                "target_slot": row.target_slot,
                "duration_ms": row.duration_ms,
                "created_at": row.created_at.isoformat() + "Z" if row.created_at else None,
            }
        )
    return out
