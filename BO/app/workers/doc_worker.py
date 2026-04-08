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

    except Exception as e:
        logger.error(f"Document processing failed for {document_id}: {e}")
        raise self.retry(exc=e, countdown=30)
    finally:
        db.close()
