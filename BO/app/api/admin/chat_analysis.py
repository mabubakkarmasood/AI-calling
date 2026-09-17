"""Admin read-only mirror for chat analysis."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.chat_project import ChatProject
from app.services.chat_analytics_read_service import (
    export_analysis_csv,
    get_analysis_map,
    get_analysis_numbers,
    get_analysis_settings,
    get_analysis_visitors,
    get_conversation_types,
    get_live_trending,
    get_number_detail,
    get_predictions,
    get_recommended_actions,
    get_zero_result_keywords,
)
from app.services.chat_analytics_service import get_analysis_keywords, get_analysis_overview
from app.utils.admin_auth import require_permission

router = APIRouter()


def _get_project(db: Session, project_id: UUID) -> ChatProject:
    project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")
    return project


@router.get("/projects/{project_id}/analysis/overview")
def admin_analysis_overview(
    project_id: UUID,
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    data = get_analysis_overview(db, project_id, from_dt=from_date, to_dt=to_date, channel=channel)
    live = get_live_trending(db, project_id)
    data["live_trending_24h"] = live["trending_24h"]
    return data


@router.get("/projects/{project_id}/analysis/keywords")
def admin_analysis_keywords(
    project_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    return get_analysis_keywords(db, project_id, page=page, page_size=page_size)


@router.get("/projects/{project_id}/analysis/numbers")
def admin_analysis_numbers(
    project_id: UUID,
    page: int = Query(1, ge=1),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    return get_analysis_numbers(db, project_id, page=page)


@router.get("/projects/{project_id}/analysis/visitors")
def admin_analysis_visitors(
    project_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    return get_analysis_visitors(db, project_id)


@router.get("/projects/{project_id}/analysis/conversation-types")
def admin_analysis_types(
    project_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    return get_conversation_types(db, project_id)


@router.get("/projects/{project_id}/analysis/map")
def admin_analysis_map(
    project_id: UUID,
    keyword: str | None = Query(None),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    return get_analysis_map(db, project_id, keyword=keyword)


@router.get("/projects/{project_id}/analysis/predictions")
def admin_analysis_predictions(
    project_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    return get_predictions(db, project_id)


@router.get("/projects/{project_id}/analysis/settings")
def admin_analysis_settings(
    project_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    project = _get_project(db, project_id)
    return get_analysis_settings(db, project)


@router.get("/projects/{project_id}/analysis/export")
def admin_analysis_export(
    project_id: UUID,
    export_type: str = Query("keywords"),
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    _get_project(db, project_id)
    csv_text = export_analysis_csv(db, project_id, export_type)
    return PlainTextResponse(csv_text, media_type="text/csv")
