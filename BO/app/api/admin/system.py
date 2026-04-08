"""Admin system settings - global config, kill switch."""
import logging
from datetime import datetime
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.system_config import SystemConfig
from app.utils.admin_auth import require_permission, get_current_admin
from app.utils.audit import log_admin_action

logger = logging.getLogger(__name__)
router = APIRouter()

DEFAULT_CONFIGS = {
    "global_kill_switch": {"enabled": False},
    "max_calls_per_minute": {"value": 10},
    "max_retries": {"value": 3},
    "default_plan": {"value": "free"},
}


class ConfigUpdate(BaseModel):
    value: dict


@router.get("/config")
def get_all_config(
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    configs = db.query(SystemConfig).all()
    result = {c.key: c.value for c in configs}
    for key, default in DEFAULT_CONFIGS.items():
        if key not in result:
            result[key] = default
    return result


@router.put("/config/{key}")
def update_config_value(
    key: str,
    data: ConfigUpdate,
    request: Request,
    admin: AdminUser = Depends(require_permission("system")),
    db: Session = Depends(get_db),
):
    config = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if config:
        config.value = data.value
        config.updated_by = admin.id
        config.updated_at = datetime.utcnow()
    else:
        config = SystemConfig(key=key, value=data.value, updated_by=admin.id)
        db.add(config)
    db.commit()
    log_admin_action(db, admin.id, admin.email, f"system.config.update.{key}", "system_config", key,
                     data.value, request.client.host if request.client else None)
    return {"status": "ok", "key": key, "value": data.value}


@router.post("/kill-switch")
def toggle_kill_switch(
    request: Request,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if admin.role != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admins can toggle kill switch")

    config = db.query(SystemConfig).filter(SystemConfig.key == "global_kill_switch").first()
    current = config.value if config else DEFAULT_CONFIGS["global_kill_switch"]
    new_enabled = not current.get("enabled", False)
    new_value = {
        "enabled": new_enabled,
        "toggled_by": admin.email,
        "toggled_at": datetime.utcnow().isoformat(),
    }

    if config:
        config.value = new_value
        config.updated_by = admin.id
        config.updated_at = datetime.utcnow()
    else:
        config = SystemConfig(key="global_kill_switch", value=new_value, updated_by=admin.id)
        db.add(config)
    db.commit()
    log_admin_action(db, admin.id, admin.email, "system.kill_switch", "system_config", "global_kill_switch",
                     new_value, request.client.host if request.client else None)
    return {"status": "ok", "kill_switch_enabled": new_enabled}
