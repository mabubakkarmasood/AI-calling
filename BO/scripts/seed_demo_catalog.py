"""
Seed Advancall-branded catalog, KB, and chat settings for the website demo tenant.

Usage:
  python scripts/seed_demo_catalog.py

Uses DEMO_TENANT_ID and DEMO_CHAT_PROJECT_IDS from .env. Idempotent - safe to re-run.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timezone

_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models.chat_project import ChatProject  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.models.product_project import ProductProject  # noqa: E402
from app.models.tenant import Tenant  # noqa: E402
from demo_advancall_content import (  # noqa: E402
    ADVANCALL_CHECKOUT_BASE,
    ADVANCALL_COMPANY_DESCRIPTION,
    ADVANCALL_COMPANY_NAME,
    ADVANCALL_STORE_DOMAIN,
    ECOMMERCE_KB_TEXT,
    PACKAGE_PRODUCTS,
    SUPPORT_KB_TEXT,
)

CATALOG_NAME = "Advancall Packages"
LEGACY_CATALOG_NAMES = ("Advancall Demo Catalog", "Advancall Packages")
SUPPORT_KB_FILENAME = "advancall-website-support-kb.txt"
ECOMMERCE_KB_FILENAME = "advancall-packages-catalog-kb.txt"


def _chat_project_map(settings) -> dict[str, str]:
    raw = (settings.DEMO_CHAT_PROJECT_IDS or "").strip()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def _upsert_text_document(
    db,
    *,
    tenant_id,
    text: str,
    original_filename: str,
    kb_type: str,
    chat_project_id=None,
    product_project_id=None,
) -> None:
    from app.services.document_service import UPLOAD_DIR, DocumentService
    from app.services.knowledge_base import KnowledgeBaseService

    q = db.query(Document).filter(
        Document.tenant_id == tenant_id,
        Document.original_filename == original_filename,
        Document.knowledge_base_type == kb_type,
    )
    if chat_project_id:
        q = q.filter(Document.chat_project_id == chat_project_id)
    if product_project_id:
        q = q.filter(Document.product_project_id == product_project_id)

    existing = q.first()
    if existing:
        try:
            kb = KnowledgeBaseService()
            kb.delete_document_embeddings(
                tenant_id=str(tenant_id),
                document_id=str(existing.id),
                knowledge_base_type=kb_type,
                chat_project_id=str(chat_project_id) if chat_project_id and kb_type == "chat_support" else None,
                product_project_id=str(product_project_id) if product_project_id and kb_type == "ecommerce" else None,
            )
        except Exception as exc:
            print(f"[kb] warning: could not clear old embeddings for {original_filename}: {exc}")
        old_path = os.path.join(UPLOAD_DIR, existing.filename)
        if os.path.isfile(old_path):
            try:
                os.remove(old_path)
            except OSError:
                pass
        db.delete(existing)
        db.flush()

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_id = uuid.uuid4()
    stored_name = f"{file_id}.txt"
    filepath = os.path.join(UPLOAD_DIR, stored_name)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(text)

    doc = Document(
        tenant_id=tenant_id,
        filename=stored_name,
        original_filename=original_filename,
        file_type="txt",
        file_size=len(text.encode("utf-8")),
        status="uploaded",
        knowledge_base_type=kb_type,
        chat_project_id=chat_project_id,
        product_project_id=product_project_id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        svc = DocumentService()
        chunks = svc.process_document(str(doc.id), str(tenant_id), db)
        print(f"[kb] {original_filename} -> {chunks} chunks ({kb_type})")
    except Exception as exc:
        print(f"[kb] FAILED {original_filename}: {exc}", file=sys.stderr)
        doc.status = "failed"
        doc.error_message = str(exc)[:500]
        db.commit()


def _configure_chat_projects(db, tenant_id, chat_map: dict[str, str]) -> None:
    from uuid import UUID

    presets = {
        "customer-support": ("Advancall Support", "Support"),
        "ecommerce-order-taker": ("Advancall Store", "Order Taker"),
    }
    for slug, (company_label, agent_name) in presets.items():
        pid = chat_map.get(slug)
        if not pid:
            continue
        try:
            cp = (
                db.query(ChatProject)
                .filter(ChatProject.id == UUID(pid), ChatProject.tenant_id == tenant_id)
                .first()
            )
        except ValueError:
            continue
        if not cp:
            continue
        cp.company_name = company_label
        cp.company_description = ADVANCALL_COMPANY_DESCRIPTION
        cp.agent_name = agent_name
        cp.embed_enabled = True
        print(f"[chat] Branded project {slug} ({cp.id})")


def main() -> None:
    settings = get_settings()
    tenant_raw = (settings.DEMO_TENANT_ID or "").strip()
    if not tenant_raw:
        print("DEMO_TENANT_ID is not set in .env", file=sys.stderr)
        sys.exit(1)

    from uuid import UUID

    tenant_id = UUID(tenant_raw)
    db = SessionLocal()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    chat_map = _chat_project_map(settings)

    try:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant:
            print(f"Tenant {tenant_id} not found", file=sys.stderr)
            sys.exit(1)

        tenant.name = "Advancall Website Demo"
        tenant.company_description = ADVANCALL_COMPANY_DESCRIPTION
        tenant.embed_enabled = True

        project = (
            db.query(ProductProject)
            .filter(
                ProductProject.tenant_id == tenant_id,
                ProductProject.name.in_(LEGACY_CATALOG_NAMES),
            )
            .first()
        )
        if not project:
            project = (
                db.query(ProductProject)
                .filter(ProductProject.tenant_id == tenant_id)
                .order_by(ProductProject.created_at.asc())
                .first()
            )
        if not project:
            project = ProductProject(tenant_id=tenant_id, name=CATALOG_NAME)
            db.add(project)
            db.flush()
            print(f"[catalog] Created {CATALOG_NAME} ({project.id})")
        else:
            project.name = CATALOG_NAME
            print(f"[catalog] Updating {CATALOG_NAME} ({project.id})")

        project.description = (
            "Official Advancall subscription packages and add-ons for the public website live demo chat."
        )
        project.status = "active"
        project.ai_order_taking_enabled = True
        project.show_store_links = True
        project.store_domain = ADVANCALL_STORE_DOMAIN
        project.checkout_base_url = ADVANCALL_CHECKOUT_BASE
        project.checkout_url_pattern = "{base}?plan={id}"
        project.buy_now_button_label = "Start free trial"
        project.whatsapp_buy_now_enabled = True
        project.google_sheet_orders_name = "Website Demo Orders"

        keep_skus = {spec["store_product_id"] for spec in PACKAGE_PRODUCTS}
        stale = (
            db.query(Product)
            .filter(
                Product.tenant_id == tenant_id,
                Product.product_project_id == project.id,
                Product.store_product_id.notin_(keep_skus),
            )
            .all()
        )
        for row in stale:
            db.delete(row)
        if stale:
            print(f"[products] Removed {len(stale)} legacy demo SKU(s)")

        created = updated = 0
        for spec in PACKAGE_PRODUCTS:
            sku = spec["store_product_id"]
            row = (
                db.query(Product)
                .filter(
                    Product.tenant_id == tenant_id,
                    Product.product_project_id == project.id,
                    Product.store_product_id == sku,
                )
                .first()
            )
            if not row:
                row = Product(tenant_id=tenant_id, product_project_id=project.id, store_product_id=sku)
                db.add(row)
                created += 1
            else:
                updated += 1

            row.name = spec["name"]
            row.brand = spec["brand"]
            row.description = spec["description"]
            row.image_url = spec["image_url"]
            row.store_url = spec["store_url"]
            row.price = spec["price"]
            row.discount_price = spec["discount_price"]
            row.currency = spec["currency"]
            row.category = spec["category"]
            row.audience = spec["audience"]
            row.color = spec["color"]
            row.color_hex = spec["color_hex"]
            row.size = spec["size"]
            row.cup_size = spec.get("cup_size")
            row.meta_keywords = spec["meta_keywords"]
            row.sort_order = spec["sort_order"]
            row.is_active = True
            row.image_vision_metadata = spec.get("image_vision_metadata")
            row.price_synced_at = now

        _configure_chat_projects(db, tenant_id, chat_map)

        ecommerce_pid = chat_map.get("ecommerce-order-taker")
        support_pid = chat_map.get("customer-support")
        if ecommerce_pid:
            try:
                cp = (
                    db.query(ChatProject)
                    .filter(ChatProject.id == UUID(ecommerce_pid), ChatProject.tenant_id == tenant_id)
                    .first()
                )
                if cp:
                    cp.product_project_id = project.id
                    cp.use_products_enabled = True
                    print(f"[chat] Ecommerce agent -> catalog {project.id}")
            except ValueError:
                pass

        db.commit()

        if support_pid:
            try:
                _upsert_text_document(
                    db,
                    tenant_id=tenant_id,
                    text=SUPPORT_KB_TEXT,
                    original_filename=SUPPORT_KB_FILENAME,
                    kb_type="chat_support",
                    chat_project_id=UUID(support_pid),
                )
            except ValueError:
                print("[kb] Invalid customer-support project id", file=sys.stderr)

        _upsert_text_document(
            db,
            tenant_id=tenant_id,
            text=ECOMMERCE_KB_TEXT,
            original_filename=ECOMMERCE_KB_FILENAME,
            kb_type="ecommerce",
            product_project_id=project.id,
        )

        print(f"[products] {created} created, {updated} updated ({len(PACKAGE_PRODUCTS)} packages/add-ons)")
        print()
        print("Website live demo chat uses this tenant - no separate marketing chatbot required.")
        print(f"Catalog: /chat/catalogs/{project.id}/products")
    finally:
        db.close()


if __name__ == "__main__":
    main()
