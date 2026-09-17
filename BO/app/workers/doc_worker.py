"""Celery tasks for document processing."""
import logging
from app.workers.celery_app import celery_app
from app.database import SessionLocal

logger = logging.getLogger(__name__)


@celery_app.task(name="process_document", bind=True, max_retries=2)
def process_document_task(self, document_id: str, tenant_id: str):
    """Process an uploaded document: parse, chunk, embed, store in Pinecone."""
    db = SessionLocal()
    try:
        from app.services.document_service import DocumentService

        svc = DocumentService()
        chunk_count = svc.process_document(document_id, tenant_id, db)
        logger.info(f"Document {document_id} processed: {chunk_count} chunks stored in Pinecone")

        from app.models.document import Document
        from app.workers.faq_worker import _queue_document_faqs

        doc = db.query(Document).filter(Document.id == document_id).first()
        if doc and doc.status == "ready" and doc.knowledge_base_type == "chat_support" and doc.chat_project_id:
            _queue_document_faqs(document_id, tenant_id)
        return chunk_count

    except Exception as e:
        logger.error(f"Document processing failed for {document_id}: {e}")
        try:
            from app.models.document import Document

            doc = db.query(Document).filter(Document.id == document_id).first()
            if doc:
                doc.status = "failed"
                doc.error_message = "Document processing failed. Please try again later."
                db.commit()
        except Exception:
            db.rollback()
        raise self.retry(exc=e, countdown=30)
    finally:
        db.close()
