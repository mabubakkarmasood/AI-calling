"""Run against live DB inside docker — verify audit + relevance with real project data."""
from __future__ import annotations

import json
import sys

from app.database import SessionLocal
from app.models.chat_analytics_event import ChatAnalyticsEvent
from app.models.chat_project import ChatProject
from app.services.chat_relevance_analytics_service import get_relevance_analytics
from app.services.chat_zero_result_audit_service import audit_zero_result_keywords
from sqlalchemy import func


def main() -> int:
    db = SessionLocal()
    try:
        projects = (
            db.query(ChatProject.id, ChatProject.company_name, ChatProject.use_products_enabled)
            .filter(ChatProject.status == "active")
            .limit(5)
            .all()
        )
        if not projects:
            print("NO_PROJECTS")
            return 1

        report: dict = {"projects": []}

        for pid, name, products_on in projects:
            zero_count = (
                db.query(func.count(ChatAnalyticsEvent.id))
                .filter(
                    ChatAnalyticsEvent.chat_project_id == pid,
                    ChatAnalyticsEvent.zero_result.is_(True),
                )
                .scalar()
                or 0
            )
            shop_with_products = (
                db.query(func.count(ChatAnalyticsEvent.id))
                .filter(
                    ChatAnalyticsEvent.chat_project_id == pid,
                    ChatAnalyticsEvent.conversation_type == "shop",
                    ChatAnalyticsEvent.products_shown_count > 0,
                )
                .scalar()
                or 0
            )

            audit = audit_zero_result_keywords(db, pid, limit=15)
            relevance = get_relevance_analytics(db, pid)

            proj = {
                "project_id": str(pid),
                "name": name,
                "catalog_connected": bool(products_on),
                "zero_events_total": int(zero_count),
                "shop_with_products": int(shop_with_products),
                "audit_items": len(audit.get("items") or []),
                "audit_chart_buckets": len(audit.get("chart") or []),
                "audit_sample": (audit.get("items") or [])[:3],
                "relevance_overall_pct": relevance.get("overall_avg_relevance_pct"),
                "relevance_shop_scored": relevance.get("shop_searches_with_products"),
                "relevance_keywords": len(relevance.get("keywords") or []),
                "relevance_daily_points": len(relevance.get("daily_series") or []),
                "relevance_sample_keywords": (relevance.get("keywords") or [])[:5],
                "issues": [],
            }

            if zero_count > 0 and not audit.get("items"):
                proj["issues"].append("zero events exist but audit returned no items")
            if shop_with_products > 0 and relevance.get("overall_avg_relevance_pct", 0) == 0:
                proj["issues"].append("shop events with products but relevance is 0%")
            if shop_with_products == 0:
                proj["issues"].append("no shop searches with products — relevance section will be empty")
            if zero_count == 0:
                proj["issues"].append("no zero-result events — audit table will be empty")

            report["projects"].append(proj)

        print(json.dumps(report, indent=2, default=str))
        any_issues = any(p["issues"] for p in report["projects"])
        return 0 if not any_issues else 2
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
