"""Live integration: shop pipeline trace against real catalog (optional, needs DB + OpenAI)."""
from __future__ import annotations

import os
import pytest

pytestmark = pytest.mark.integration

QUERIES = [
    ("hair serum", ("alpha", "gemma", "beta")),
    ("gift for my wife", ("beta",)),
    ("red lipstick", ("gemma", "alpha")),
]


@pytest.fixture(scope="module")
def live_project(db_session):
    from app.models.chat_project import ChatProject

    project = (
        db_session.query(ChatProject)
        .filter(ChatProject.use_products_enabled == True)
        .filter(ChatProject.product_project_id.isnot(None))
        .order_by(ChatProject.updated_at.desc())
        .first()
    )
    if not project:
        pytest.skip("No catalog-enabled chat project in database")
    tenant = project.tenant
    if not tenant:
        pytest.skip("Project tenant missing")
    return tenant, project


@pytest.mark.parametrize("query,allowed_modes", QUERIES)
def test_shop_pipeline_live_trace(db_session, live_project, query, allowed_modes, caplog):
    if not os.environ.get("OPENAI_API_KEY"):
        pytest.skip("OPENAI_API_KEY not set")

    import logging
    from app.services.support_chat_service import generate_support_reply

    caplog.set_level(logging.INFO, logger="app.services.support_chat_service")

    tenant, project = live_project
    reply = generate_support_reply(
        db_session,
        tenant,
        query,
        project=project,
        channel="embed",
    )

    pipeline_logs = [r.message for r in caplog.records if "SHOP_PIPELINE" in r.message]
    assert pipeline_logs, "Expected SHOP_PIPELINE logs"
    assert any("stage=llm_analyze" in m for m in pipeline_logs)
    assert any("search_mode=" in m for m in pipeline_logs)

    analyze_log = next(m for m in pipeline_logs if "stage=llm_analyze" in m)
    mode = ""
    for part in analyze_log.split(" | "):
        if part.startswith("search_mode="):
            mode = part.split("=", 1)[1]
            break
    assert mode in allowed_modes, f"query={query!r} mode={mode} not in {allowed_modes}"

    assert isinstance(reply.text, str) and reply.text.strip()
    print(f"\nQUERY: {query}")
    for line in pipeline_logs:
        print(line)
    print(f"REPLY: {reply.text}")
    print(f"PRODUCTS: {[p.get('name') for p in reply.products or []]}")
