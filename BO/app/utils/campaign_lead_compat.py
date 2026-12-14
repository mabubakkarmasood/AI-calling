"""Detect campaign_leads table (multi-campaign membership migration)."""
from __future__ import annotations

from sqlalchemy import inspect
from sqlalchemy.orm import Session


def campaign_leads_table_exists(db: Session) -> bool:
    try:
        bind = db.get_bind()
        return "campaign_leads" in set(inspect(bind).get_table_names())
    except Exception:
        return False