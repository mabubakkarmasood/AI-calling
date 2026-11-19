"""Encrypted appointment provider config on chat projects."""
from __future__ import annotations

from typing import Any

from app.models.chat_project import ChatProject
from app.utils.encryption import decrypt_data, encrypt_data


def load_project_appointment_config(project: ChatProject) -> dict[str, Any]:
    raw = project.appointment_config_encrypted
    if not raw:
        return {}
    try:
        data = decrypt_data(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_project_appointment_config(project: ChatProject, config: dict[str, Any]) -> None:
    project.appointment_config_encrypted = encrypt_data(config)
