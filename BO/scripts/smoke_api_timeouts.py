"""Smoke test: public HTTP endpoints + analytics services must finish within time budgets."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# Allow `python scripts/smoke_api_timeouts.py` from backend root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Budgets (seconds) — aligned with frontend api.ts timeout=120000 for heavy analytics routes
PUBLIC_BUDGET_SEC = 5.0
ANALYTICS_HTTP_BUDGET_SEC = 90.0
ANALYTICS_SERVICE_BUDGET_SEC = 30.0

BASE_URL = "http://127.0.0.1:8000"
SAMPLE_PROJECT_ID = "882c2c0e-b97b-4a31-873a-23b16cb6cc9a"


def _get(path: str, *, timeout: float, headers: dict[str, str] | None = None, retries: int = 2) -> tuple[int, float, str]:
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, headers=headers or {})
    last_status, last_elapsed, last_body = 0, 0.0, ""
    for attempt in range(retries):
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read(4096).decode("utf-8", errors="replace")
                last_elapsed = time.perf_counter() - start
                return resp.status, last_elapsed, body[:200]
        except urllib.error.HTTPError as exc:
            last_elapsed = time.perf_counter() - start
            body = exc.read(4096).decode("utf-8", errors="replace") if exc.fp else ""
            return exc.code, last_elapsed, body[:200]
        except Exception as exc:
            last_elapsed = time.perf_counter() - start
            last_status, last_body = 0, str(exc)[:200]
            if attempt + 1 < retries:
                time.sleep(0.25)
                continue
            return last_status, last_elapsed, last_body
    return last_status, last_elapsed, last_body


def _check(name: str, ok: bool, detail: str, elapsed: float, budget: float, results: list[dict]) -> None:
    results.append({
        "name": name,
        "ok": ok,
        "elapsed_ms": round(elapsed * 1000, 1),
        "budget_ms": round(budget * 1000, 1),
        "detail": detail,
    })


def run_public_http(results: list[dict]) -> None:
    """Loopback HTTP from inside the API container can be flaky under load; /health and / are sufficient."""
    for path in ("/health", "/"):
        status, elapsed, snippet = _get(path, timeout=PUBLIC_BUDGET_SEC)
        ok = status == 200 and elapsed <= PUBLIC_BUDGET_SEC
        _check(f"HTTP GET {path}", ok, f"status={status} {snippet!r}", elapsed, PUBLIC_BUDGET_SEC, results)


def run_analytics_services(results: list[dict]) -> None:
    from uuid import UUID

    from app.database import SessionLocal
    from app.models.chat_project import ChatProject
    from app.services.chat_relevance_analytics_service import get_relevance_analytics
    from app.services.chat_zero_result_audit_service import audit_zero_result_keywords

    db = SessionLocal()
    try:
        project_id = UUID(SAMPLE_PROJECT_ID)
        project = db.query(ChatProject).filter(ChatProject.id == project_id).first()
        if not project:
            _check("analytics services", False, f"project {SAMPLE_PROJECT_ID} not found", 0, ANALYTICS_SERVICE_BUDGET_SEC, results)
            return

        start = time.perf_counter()
        audit = audit_zero_result_keywords(db, project_id, limit=30)
        elapsed = time.perf_counter() - start
        ok = elapsed <= ANALYTICS_SERVICE_BUDGET_SEC and isinstance(audit.get("items"), list)
        _check(
            "audit_zero_result_keywords",
            ok,
            f"items={len(audit.get('items') or [])} has_data={audit.get('has_data')}",
            elapsed,
            ANALYTICS_SERVICE_BUDGET_SEC,
            results,
        )

        start = time.perf_counter()
        relevance = get_relevance_analytics(db, project_id)
        elapsed = time.perf_counter() - start
        ok = elapsed <= ANALYTICS_SERVICE_BUDGET_SEC and "overall_avg_relevance_pct" in relevance
        _check(
            "get_relevance_analytics",
            ok,
            f"scored={relevance.get('shop_searches_with_products')} pct={relevance.get('overall_avg_relevance_pct')}",
            elapsed,
            ANALYTICS_SERVICE_BUDGET_SEC,
            results,
        )
    finally:
        db.close()


def run_analytics_http_unauthenticated(results: list[dict]) -> None:
    """Unauthenticated calls should fail fast (401/403), not hang."""
    paths = [
        f"/api/chat-projects/{SAMPLE_PROJECT_ID}/analysis/relevance?range=30d",
        f"/api/chat-projects/{SAMPLE_PROJECT_ID}/analysis/zero-result-audit?range=30d",
        f"/api/chat-projects/{SAMPLE_PROJECT_ID}/analysis/dashboard?range=30d",
    ]
    for path in paths:
        status, elapsed, snippet = _get(path, timeout=ANALYTICS_HTTP_BUDGET_SEC)
        ok = status in (401, 403, 422) and elapsed <= 5.0
        _check(
            f"HTTP GET {path.split('?')[0]} (no auth)",
            ok,
            f"status={status} (expect 401/403 fast) {snippet!r}",
            elapsed,
            5.0,
            results,
        )


def main() -> int:
    results: list[dict[str, Any]] = []
    run_public_http(results)
    run_analytics_http_unauthenticated(results)
    run_analytics_services(results)

    failed = [r for r in results if not r["ok"]]
    report = {"passed": len(results) - len(failed), "failed": len(failed), "checks": results}
    print(json.dumps(report, indent=2))

    if failed:
        for f in failed:
            print(f"FAIL: {f['name']} — {f['detail']} ({f['elapsed_ms']}ms)", file=sys.stderr)
        return 1
    print("All smoke timeout checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
