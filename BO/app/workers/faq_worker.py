"""Celery tasks for FAQ generation after KB upload or product changes."""
import logging
import os

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="generate_document_faqs", bind=True, max_retries=2)
def generate_document_faqs_task(self, document_id: str, tenant_id: str):
    from app.database import SessionLocal
    from app.models.chat_project import ChatProject
    from app.models.document import Document
    from app.services.document_service import DocumentService, UPLOAD_DIR
    from app.services.faq_service import generate_document_faqs

    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc or doc.knowledge_base_type != "chat_support" or not doc.chat_project_id:
            return 0
        project = db.query(ChatProject).filter(ChatProject.id == doc.chat_project_id).first()
        if not project:
            return 0

        filepath = os.path.join(UPLOAD_DIR, doc.filename)
        svc = DocumentService()
        text = svc._extract_text(filepath, doc.file_type)
        count = generate_document_faqs(
            db,
            doc.tenant_id,
            doc.id,
            doc.chat_project_id,
            text,
            project.company_name,
        )
        logger.info("Generated %s FAQ entries for document %s", count, document_id)
        from app.services.chat_project_kb_profile_service import queue_rebuild_chat_project_kb_profile

        queue_rebuild_chat_project_kb_profile(str(doc.chat_project_id), tenant_id)
        return count
    except Exception as e:
        logger.error("FAQ generation failed for document %s: %s", document_id, e)
        raise self.retry(exc=e, countdown=60)
    finally:
        db.close()


@celery_app.task(name="generate_product_faqs", bind=True, max_retries=2)
def generate_product_faqs_task(self, product_id: str, tenant_id: str):
    from app.database import SessionLocal
    from app.models.product import Product
    from app.services.faq_service import generate_product_faqs

    db = SessionLocal()
    try:
        product = db.query(Product).filter(Product.id == product_id, Product.tenant_id == tenant_id).first()
        if not product:
            return 0
        count = generate_product_faqs(db, product.tenant_id, product)
        logger.info("Generated %s FAQ entries for product %s", count, product_id)
        return count
    except Exception as e:
        logger.error("FAQ generation failed for product %s: %s", product_id, e)
        raise self.retry(exc=e, countdown=30)
    finally:
        db.close()


@celery_app.task(name="rebuild_chat_project_kb_profile", bind=True, max_retries=2)
def rebuild_chat_project_kb_profile_task(self, chat_project_id: str, tenant_id: str):
    from uuid import UUID

    from app.database import SessionLocal
    from app.services.chat_project_kb_profile_service import rebuild_chat_project_kb_profile

    db = SessionLocal()
    try:
        rebuild_chat_project_kb_profile(db, UUID(chat_project_id))
    except Exception as e:
        logger.error("KB profile rebuild failed project=%s: %s", chat_project_id, e)
        raise self.retry(exc=e, countdown=90)
    finally:
        db.close()


def _queue_document_faqs(document_id: str, tenant_id: str) -> None:
    try:
        generate_document_faqs_task.delay(document_id, tenant_id)
    except Exception as e:
        logger.warning("Could not queue document FAQ task: %s", e)


def _queue_product_faqs(product_id: str, tenant_id: str) -> None:
    try:
        generate_product_faqs_task.delay(product_id, tenant_id)
    except Exception as e:
        logger.warning("Could not queue product FAQ task: %s", e)
