"""Run live shop pipeline traces against the real catalog (requires DB + OpenAI).

Usage (inside backend container):
  python scripts/trace_shop_pipeline.py
  python scripts/trace_shop_pipeline.py --company Molako
  python scripts/trace_shop_pipeline.py --project-id <uuid> --queries "hair serum" "gift for wife"
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Allow running as `python scripts/trace_shop_pipeline.py` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

DEFAULT_QUERIES = [
    "hair serum",
    "nighty",
    "gift for my wife",
    "red lipstick",
    "do you have hair serum",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Trace shop pipeline against live catalog")
    parser.add_argument("--company", default="", help="Filter chat project by company name")
    parser.add_argument("--project-id", default="", help="Chat project UUID")
    parser.add_argument("--queries", nargs="*", default=DEFAULT_QUERIES)
    args = parser.parse_args()

    from app.database import SessionLocal
    from app.models.chat_project import ChatProject
    from app.models.tenant import Tenant
    from app.services.support_chat_service import generate_support_reply

    db = SessionLocal()
    try:
        project = None
        if args.project_id:
            project = db.query(ChatProject).filter(ChatProject.id == args.project_id).first()
        elif args.company:
            project = (
                db.query(ChatProject)
                .filter(ChatProject.company_name.ilike(f"%{args.company.strip()}%"))
                .filter(ChatProject.use_products_enabled == True)
                .first()
            )
        else:
            project = (
                db.query(ChatProject)
                .filter(ChatProject.use_products_enabled == True)
                .filter(ChatProject.product_project_id.isnot(None))
                .order_by(ChatProject.updated_at.desc())
                .first()
            )
        if not project:
            print("No chat project with catalog found.")
            return 1

        tenant = db.query(Tenant).filter(Tenant.id == project.tenant_id).first()
        if not tenant:
            print("Tenant not found for project.")
            return 1

        print(
            f"\n=== Pipeline trace: {project.company_name} "
            f"(project={project.id}, catalog={project.product_project_id}) ===\n"
        )

        for q in args.queries:
            print(f"\n--- Customer query: {q!r} ---")
            try:
                reply = generate_support_reply(
                    db,
                    tenant,
                    q,
                    project=project,
                    channel="embed",
                )
                names = [p.get("name") for p in (reply.products or [])]
                print(f"Reply: {reply.text}")
                print(f"Products ({len(names)}): {names}")
                print(f"Tokens: in={reply.input_tokens} out={reply.output_tokens}")
            except Exception as exc:
                print(f"ERROR: {exc}")
                logging.exception("pipeline trace failed for %r", q)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
