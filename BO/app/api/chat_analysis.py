"""Chat intelligence and analysis endpoints (per chat project)."""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.chat_project import ChatProject
from app.schemas.chat_analysis import (
    AnalysisKeywordsResponse,
    AnalysisOverviewResponse,
    AnalysisSettingsResponse,
    AnalysisSettingsUpdate,
    CombinedKeywordsResponse,
    ConversationTypesResponse,
    KeywordSearchersResponse,
    MapResponse,
    PredictionsResponse,
    RecommendedActionsResponse,
    TermProductsResponse,
    ZeroResultResponse,
    ZeroResultAuditResponse,
    RelevanceAnalyticsResponse,
    RelevanceBackfillResponse,
)
from app.services.analytics_time_range import RANGE_PRESETS
from app.services.chat_analytics_dashboard_service import (
    get_dashboard,
    get_ml_panel,
    get_secondary_context,
    update_train_schedule,
)
from app.services.chat_analytics_read_service import (
    cluster_keywords,
    detect_anomalies,
    export_analysis_csv,
    get_keyword_searchers,
    get_analysis_map,
    get_analysis_settings,
    get_combined_keywords,
    get_conversation_types,
    get_live_trending,
    get_predictions,
    get_recommended_actions,
    get_term_products,
    get_zero_result_keywords,
    record_conversion,
    update_analysis_settings,
)
from app.services.chat_analytics_service import get_analysis_keywords, get_analysis_overview, run_analytics_backfill
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()


def _get_project(db: Session, tenant_id: UUID, project_id: UUID) -> ChatProject:
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")
    return project


class ConversionWebhookBody(BaseModel):
    session_id: str | None = None
    phone: str | None = None
    order_ref: str = Field(..., min_length=1)


class TrainScheduleUpdate(BaseModel):
    schedule: str | None = Field(None, description="off | daily | weekly")
    train_time: str | None = Field(None, description="HH:MM")
    timezone: str | None = Field(None, description="IANA timezone e.g. UTC, America/Los_Angeles")


@router.get("/{project_id}/analysis/dashboard")
def analysis_dashboard(
    project_id: UUID,
    range_preset: str | None = Query("1w", alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    keyword_page: int = Query(1, ge=1),
    keyword_page_size: int = Query(25, ge=1, le=100),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    preset = (range_preset or "1w").lower()
    if preset not in RANGE_PRESETS and from_date is None:
        preset = "1w"
    return get_dashboard(
        db,
        project,
        range_preset=preset if from_date is None else None,
        from_dt=from_date,
        to_dt=to_date,
        channel=channel,
        keyword_page=keyword_page,
        keyword_page_size=keyword_page_size,
    )


@router.get("/{project_id}/analysis/context")
def analysis_secondary_context(
    project_id: UUID,
    phone: str | None = Query(None),
    session_id: str | None = Query(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    if not phone and not session_id:
        raise HTTPException(status_code=400, detail="phone or session_id required")
    return get_secondary_context(db, project_id, phone=phone, session_id=session_id)


@router.get("/{project_id}/analysis/ml")
def analysis_ml_panel(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    return get_ml_panel(db, project)


@router.post("/{project_id}/analysis/ml/train")
def analysis_ml_train_now(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    panel = get_ml_panel(db, project)
    if not panel.get("can_train_now"):
        raise HTTPException(
            status_code=400,
            detail=panel.get("last_train_message") or "Training not available (check 500 numbers, cooldown, or LightGBM)",
        )
    from app.workers.chat_analytics_worker import analytics_train_project

    task = analytics_train_project.delay(str(project_id))
    project.analytics_last_train_status = "queued"
    project.analytics_last_train_message = "Queued for training…"
    db.commit()
    return {"status": "queued", "task_id": task.id, "estimate": panel.get("train_duration_estimate")}


@router.patch("/{project_id}/analysis/ml/schedule")
def analysis_ml_schedule(
    project_id: UUID,
    body: TrainScheduleUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    return update_train_schedule(
        db,
        project,
        schedule=body.schedule,
        train_time=body.train_time,
        timezone=body.timezone,
    )


@router.post("/{project_id}/analysis/backfill")
def analysis_backfill(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Import analytics from existing chat history (for projects deployed before analytics)."""
    _get_project(db, tenant_id, project_id)
    try:
        from app.workers.chat_analytics_worker import analytics_backfill_project

        task = analytics_backfill_project.delay(str(project_id))
        return {"status": "queued", "task_id": task.id}
    except Exception:
        result = run_analytics_backfill(db, project_id)
        return {"status": "completed", **result}


@router.get("/{project_id}/analysis/overview", response_model=AnalysisOverviewResponse)
def analysis_overview(
    project_id: UUID,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None, description="embed | whatsapp"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range

    project = _get_project(db, tenant_id, project_id)
    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    data = get_analysis_overview(
        db,
        project_id,
        from_dt=start,
        to_dt=end,
        channel=channel,
    )
    live = get_live_trending(db, project_id)
    data["live_trending_24h"] = live["trending_24h"]
    data["new_terms_this_week"] = live["new_terms_this_week"]
    return data


@router.get("/{project_id}/analysis/keywords", response_model=AnalysisKeywordsResponse)
def analysis_keywords(
    project_id: UUID,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None, description="embed | whatsapp"),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range

    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    return get_analysis_keywords(
        db,
        project_id,
        from_dt=start,
        to_dt=end,
        channel=channel,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/{project_id}/analysis/conversation-types", response_model=ConversationTypesResponse)
def analysis_conversation_types(
    project_id: UUID,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range

    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    return get_conversation_types(db, project_id, from_dt=start, to_dt=end, channel=channel)


@router.get("/{project_id}/analysis/map", response_model=MapResponse)
def analysis_map(
    project_id: UUID,
    keyword: str | None = Query(None),
    layer: str = Query("chat", description="chat | market"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    if layer == "market" and not project.analytics_external_market_enabled:
        raise HTTPException(status_code=403, detail="External market data is not enabled for this project")
    return get_analysis_map(db, project_id, keyword=keyword, layer=layer)


@router.get("/{project_id}/analysis/keywords/zero-result", response_model=ZeroResultResponse)
def analysis_zero_result(
    project_id: UUID,
    limit: int = Query(50, ge=1, le=200),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return get_zero_result_keywords(db, project_id, limit=limit)


@router.get("/{project_id}/analysis/zero-result-audit", response_model=ZeroResultAuditResponse)
def analysis_zero_result_audit(
    project_id: UUID,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    limit: int = Query(30, ge=1, le=50),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range
    from app.services.chat_zero_result_audit_service import audit_zero_result_keywords

    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    return audit_zero_result_keywords(
        db, project_id, from_dt=start, to_dt=end, channel=channel, limit=limit,
        page=page, page_size=page_size,
    )


@router.get("/{project_id}/analysis/relevance", response_model=RelevanceAnalyticsResponse)
def analysis_relevance(
    project_id: UUID,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range
    from app.services.chat_relevance_analytics_service import get_relevance_analytics

    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    return get_relevance_analytics(
        db, project_id, from_dt=start, to_dt=end, channel=channel,
    )


@router.post("/{project_id}/analysis/relevance/backfill", response_model=RelevanceBackfillResponse)
def analysis_relevance_backfill(
    project_id: UUID,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    limit: int = Query(5000, ge=1, le=20000),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range
    from app.services.chat_relevance_analytics_service import backfill_relevance_scores

    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    return backfill_relevance_scores(
        db, project_id, from_dt=start, to_dt=end, channel=channel, limit=limit,
    )


@router.get("/{project_id}/analysis/keywords/{term}/products", response_model=TermProductsResponse)
def analysis_term_products(
    project_id: UUID,
    term: str,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return get_term_products(db, project_id, term)


@router.get("/{project_id}/analysis/keywords/{term}/searchers", response_model=KeywordSearchersResponse)
def analysis_keyword_searchers(
    project_id: UUID,
    term: str,
    range_preset: str | None = Query(None, alias="range"),
    from_date: datetime | None = Query(None, alias="from"),
    to_date: datetime | None = Query(None, alias="to"),
    channel: str | None = Query(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    from app.services.analytics_time_range import resolve_time_range

    start, end, _ = resolve_time_range(
        range_preset=range_preset,
        from_dt=from_date,
        to_dt=to_date,
        project_created_at=project.created_at,
    )
    return get_keyword_searchers(
        db,
        project_id,
        term,
        from_dt=start,
        to_dt=end,
        channel=channel,
    )


@router.get("/{project_id}/analysis/recommended-actions", response_model=RecommendedActionsResponse)
def analysis_recommended_actions(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return get_recommended_actions(db, project_id)


@router.get("/{project_id}/analysis/predictions", response_model=PredictionsResponse)
def analysis_predictions(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return get_predictions(db, project_id)


@router.get("/{project_id}/analysis/keywords/combined", response_model=CombinedKeywordsResponse)
def analysis_combined_keywords(
    project_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    if not project.analytics_external_market_enabled:
        raise HTTPException(status_code=403, detail="External market data is not enabled")
    return get_combined_keywords(db, project_id, page=page, page_size=page_size)


@router.get("/{project_id}/analysis/clusters")
def analysis_clusters(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return cluster_keywords(db, project_id)


@router.get("/{project_id}/analysis/anomalies")
def analysis_anomalies(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return detect_anomalies(db, project_id)


@router.get("/{project_id}/analysis/settings", response_model=AnalysisSettingsResponse)
def analysis_settings_get(
    project_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    return get_analysis_settings(db, project)


@router.patch("/{project_id}/analysis/settings", response_model=AnalysisSettingsResponse)
def analysis_settings_patch(
    project_id: UUID,
    body: AnalysisSettingsUpdate,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    project = _get_project(db, tenant_id, project_id)
    return update_analysis_settings(db, project, body.model_dump(exclude_unset=True))


@router.get("/{project_id}/analysis/export")
def analysis_export(
    project_id: UUID,
    export_type: str = Query("keywords", description="keywords"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    if export_type != "keywords":
        raise HTTPException(status_code=400, detail="export_type must be keywords")
    csv_text = export_analysis_csv(db, project_id, export_type)
    filename = f"chat-analysis-{export_type}-{project_id}.csv"
    return PlainTextResponse(
        csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{project_id}/analysis/conversions")
def analysis_conversion_webhook(
    project_id: UUID,
    body: ConversionWebhookBody,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    _get_project(db, tenant_id, project_id)
    return record_conversion(
        db,
        project_id,
        session_id=body.session_id,
        phone=body.phone,
        order_ref=body.order_ref,
    )
