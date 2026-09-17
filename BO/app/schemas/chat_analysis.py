"""Schemas for chat intelligence / analysis APIs."""
from typing import Any, Optional

from pydantic import BaseModel, Field


class AnalysisOverviewResponse(BaseModel):
    from_: str = Field(alias="from")
    to: str
    channel_filter: str
    total_events: int
    unique_whatsapp_numbers: int
    unique_website_sessions: int
    whatsapp_contacts_total: int
    zero_result_events: int
    handoff_events: int
    conversation_types: dict[str, int]
    conversation_types_pct: dict[str, float]
    channel_split: dict[str, int]
    daily_events: list[dict[str, Any]]
    engine: str
    engine_label: str
    shop_events_total: int
    lightgbm_min_numbers: int
    lightgbm_min_shop_events: int
    unique_searchers: int = 0
    live_trending_24h: list[dict[str, Any]] = Field(default_factory=list)
    new_terms_this_week: list[str] = Field(default_factory=list)
    range_preset: Optional[str] = None
    time_series: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class KeywordRowResponse(BaseModel):
    keyword: str
    count: int
    score: float
    zero_results: int
    shop_count: int
    handoff_count: int = 0
    unique_searchers: int = 0
    channel_split: dict[str, int]
    top_products: list[dict[str, Any]]
    market_interest_index: Optional[int] = None
    trend_direction: Optional[str] = None


class AnalysisKeywordsResponse(BaseModel):
    from_: str = Field(alias="from")
    to: str
    channel_filter: str
    search: Optional[str] = None
    keywords: list[KeywordRowResponse]
    total: int
    page: int
    page_size: int
    total_pages: int

    model_config = {"populate_by_name": True}


class ConversationTypesResponse(BaseModel):
    from_: str = Field(alias="from")
    to: str
    conversation_types: dict[str, int]
    conversation_types_pct: dict[str, float]
    channel_split: dict[str, int]
    daily_series: list[dict[str, Any]]

    model_config = {"populate_by_name": True}


class NumberRowResponse(BaseModel):
    phone: Optional[str]
    message_count: int
    shop_count: int
    faq_count: int
    handoff_count: int
    zero_result_count: int
    intent_score: float
    intent_score_rule: Optional[float] = None
    intent_score_ml: Optional[float] = None
    confidence: Optional[str] = None
    country_code: Optional[str] = None
    top_keywords: list[dict[str, Any]] = Field(default_factory=list)
    first_seen_at: Optional[str] = None
    last_seen_at: Optional[str] = None


class NumbersListResponse(BaseModel):
    numbers: list[NumberRowResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    ml_active: bool = False


class VisitorRowResponse(BaseModel):
    session_id: str
    message_count: int
    shop_count: int
    faq_count: int
    handoff_count: int
    intent_score: Optional[float] = None
    country_code: Optional[str] = None
    region: Optional[str] = None
    top_keywords: list[dict[str, Any]] = Field(default_factory=list)
    first_seen_at: Optional[str] = None
    last_seen_at: Optional[str] = None


class VisitorsListResponse(BaseModel):
    visitors: list[VisitorRowResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class MapPoint(BaseModel):
    country_code: str
    region: str
    event_count: int
    unique_phones: int = 0
    interest_index: Optional[int] = None


class MapResponse(BaseModel):
    layer: str
    keyword: Optional[str] = None
    points: list[MapPoint] = Field(default_factory=list)
    regions: list[dict[str, Any]] = Field(default_factory=list)


class ZeroResultResponse(BaseModel):
    zero_result_keywords: list[dict[str, Any]]
    total: int


class TermProductsResponse(BaseModel):
    keyword: str
    products: list[dict[str, Any]]


class KeywordSearcherRow(BaseModel):
    identifier: str
    identifier_type: str
    phone: Optional[str] = None
    session_id: Optional[str] = None
    channel: str
    search_count: int
    last_question: Optional[str] = None
    sample_questions: list[str] = Field(default_factory=list)


class KeywordSearchersResponse(BaseModel):
    keyword: str
    from_: str = Field(alias="from")
    to: str
    searchers: list[KeywordSearcherRow]
    total_searchers: int
    total_searches: int

    model_config = {"populate_by_name": True}


class RecommendedAction(BaseModel):
    type: str
    title: str
    detail: str


class RecommendedActionsResponse(BaseModel):
    actions: list[RecommendedAction]


class PredictionsResponse(BaseModel):
    trending_terms: list[dict[str, Any]]
    forecasts: list[dict[str, Any]]
    alerts: list[dict[str, Any]]


class CombinedKeywordsResponse(AnalysisKeywordsResponse):
    market_enabled: bool = False


class AnalysisSettingsResponse(BaseModel):
    analytics_hybrid_enabled: bool
    analytics_geo_enabled: bool
    analytics_external_market_enabled: bool
    analytics_retention_days: int
    analytics_force_rules_only: bool
    engine: str
    engine_label: str
    unique_whatsapp_numbers: int
    shop_events_total: int
    lightgbm_min_numbers: int
    lightgbm_min_shop_events: int


class AnalysisSettingsUpdate(BaseModel):
    analytics_hybrid_enabled: Optional[bool] = None
    analytics_geo_enabled: Optional[bool] = None
    analytics_external_market_enabled: Optional[bool] = None
    analytics_retention_days: Optional[int] = None
    analytics_force_rules_only: Optional[bool] = None


class ZeroResultAuditItem(BaseModel):
    keyword: str
    zero_count: int
    catalog_match_count: int
    catalog_sample_products: list[str] = Field(default_factory=list)
    reason: str
    reason_label: str
    fix_configured: bool = False
    sample_queries: list[str] = Field(default_factory=list)


class ZeroResultAuditResponse(BaseModel):
    project_id: str
    from_: str = Field(alias="from")
    to: str
    channel_filter: str = "all"
    catalog_connected: bool
    has_data: bool = False
    items: list[ZeroResultAuditItem]
    summary: dict[str, int] = Field(default_factory=dict)
    chart: list[dict[str, Any]] = Field(default_factory=list)
    total_zero_events: int = 0
    total_items: int = 0
    page: int = 1
    page_size: int = 10

    model_config = {"populate_by_name": True}


class RelevanceAnalyticsResponse(BaseModel):
    project_id: str
    from_: str = Field(alias="from")
    to: str
    channel_filter: str = "all"
    has_data: bool = False
    overall_avg_relevance_pct: float
    good_match_rate_pct: float
    shop_searches_with_products: int
    target_relevance_pct: float = 70.0
    daily_series: list[dict[str, Any]] = Field(default_factory=list)
    keywords: list[dict[str, Any]] = Field(default_factory=list)
    low_relevance_examples: list[dict[str, Any]] = Field(default_factory=list)
    chart_keywords: list[dict[str, Any]] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class RelevanceBackfillResponse(BaseModel):
    project_id: str
    from_: str = Field(alias="from")
    to: str
    channel_filter: str = "all"
    updated: int = 0
    skipped: int = 0
    scanned: int = 0

    model_config = {"populate_by_name": True}
