import os
import logging
import uuid as uuid_mod
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.database import get_db
from app.models.document import Document
from app.schemas.document import DocumentResponse, DocumentListResponse, KnowledgeBaseQuery, KnowledgeBaseResult
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id
from app.services.chat_project_kb_profile_service import queue_rebuild_chat_project_kb_profile

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.get("", response_model=DocumentListResponse)
def list_documents(
    knowledge_base_type: str | None = None,
    chat_project_id: UUID | None = None,
    product_project_id: UUID | None = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List documents. Filter by knowledge_base_type and project scope."""
    from sqlalchemy import or_
    q = db.query(Document).filter(Document.tenant_id == tenant_id)
    if knowledge_base_type == "calling":
        q = q.filter(or_(Document.knowledge_base_type == "calling", Document.knowledge_base_type.is_(None)))
    elif knowledge_base_type == "chat_support":
        q = q.filter(Document.knowledge_base_type == "chat_support")
        if chat_project_id:
            q = q.filter(Document.chat_project_id == chat_project_id)
    elif knowledge_base_type == "ecommerce":
        q = q.filter(Document.knowledge_base_type == "ecommerce")
        if product_project_id:
            q = q.filter(Document.product_project_id == product_project_id)
    docs = q.order_by(Document.created_at.desc()).all()
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(d) for d in docs],
        total=len(docs),
    )


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    knowledge_base_type: str = Form("calling"),  # calling | chat_support | ecommerce
    chat_project_id: str | None = Form(None),
    product_project_id: str | None = Form(None),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Upload a document for the knowledge base."""
    kb_type = (knowledge_base_type or "calling").strip().lower()
    if kb_type not in ("calling", "chat_support", "ecommerce"):
        raise HTTPException(status_code=400, detail="knowledge_base_type must be calling, chat_support, or ecommerce")

    project_uuid = None
    catalog_uuid = None
    if kb_type == "chat_support":
        if not chat_project_id:
            raise HTTPException(status_code=400, detail="chat_project_id is required for chat support documents")
        try:
            project_uuid = UUID(chat_project_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid chat_project_id")
        from app.models.chat_project import ChatProject
        project = (
            db.query(ChatProject)
            .filter(ChatProject.id == project_uuid, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not project:
            raise HTTPException(status_code=404, detail="Chat project not found")
    elif kb_type == "ecommerce":
        if not product_project_id:
            raise HTTPException(status_code=400, detail="product_project_id is required for ecommerce documents")
        try:
            catalog_uuid = UUID(product_project_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid product_project_id")
        from app.models.product_project import ProductProject
        catalog = (
            db.query(ProductProject)
            .filter(ProductProject.id == catalog_uuid, ProductProject.tenant_id == tenant_id)
            .first()
        )
        if not catalog:
            raise HTTPException(status_code=404, detail="Product catalog not found")

    if kb_type == "calling":
        feature_key = "knowledge_base_calling"
    elif kb_type == "ecommerce":
        feature_key = "knowledge_base_ecommerce"
    else:
        feature_key = "knowledge_base_chat"
    from app.services.feature_usage_registry import FeatureUsageRegistry

    reg = FeatureUsageRegistry(db)
    allowed, error_msg, current, limit = reg.check_allowed(tenant_id, feature_key)
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": error_msg,
                "feature": feature_key,
                "current_usage": current,
                "limit": limit,
                "upgrade_url": "/billing",
            },
        )

    # Validate file type
    allowed_types = {
        "application/pdf": "pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
        "text/plain": "txt",
        "text/csv": "csv",
        "application/vnd.ms-excel": "xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    }
    content_type = file.content_type or ""
    file_ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename else ""
    allowed_exts = ("pdf", "docx", "txt", "csv", "xlsx", "xls")

    if content_type not in allowed_types and file_ext not in allowed_exts:
        raise HTTPException(status_code=400, detail="Unsupported file type. Allowed: PDF, DOCX, TXT, CSV, XLSX")

    file_type = allowed_types.get(content_type, file_ext)
    # Normalize xls -> xlsx
    if file_type == "xls":
        file_type = "xlsx"

    # Save file
    file_id = str(uuid_mod.uuid4())
    filename = f"{file_id}.{file_type}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    # Create document record
    doc = Document(
        tenant_id=tenant_id,
        filename=filename,
        original_filename=file.filename or "unknown",
        file_type=file_type,
        file_size=len(content),
        status="uploaded",
        knowledge_base_type=kb_type,
        chat_project_id=project_uuid,
        product_project_id=catalog_uuid,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Parsing + embedding a large file takes minutes, so hand it to Celery and
    # let the client poll the document status. Inline is the no-broker fallback.
    queued = False
    try:
        from app.workers.doc_worker import process_document_task

        process_document_task.delay(str(doc.id), str(tenant_id))
        queued = True
        doc.status = "processing"
        db.commit()
        db.refresh(doc)
    except Exception as e:
        logger.warning(f"Could not queue document processing for {doc.id}: {e}")

    if not queued:
        from app.services.document_service import DocumentService
        try:
            svc = DocumentService()
            svc.process_document(str(doc.id), str(tenant_id), db)
            db.refresh(doc)
        except Exception as e:
            logger.error(f"Document processing failed for {doc.id}: {e}")
            doc.status = "failed"
            doc.error_message = "Document processing failed. Please try again later."
            db.commit()
            db.refresh(doc)

    if doc.status == "ready" and kb_type == "chat_support" and project_uuid:
        from app.workers.faq_worker import _queue_document_faqs

        _queue_document_faqs(str(doc.id), str(tenant_id))

    return DocumentResponse.model_validate(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Delete a document and its embeddings."""
    doc = db.query(Document).filter(Document.id == document_id, Document.tenant_id == tenant_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Delete embeddings from knowledge base
    from app.services.knowledge_base import KnowledgeBaseService
    try:
        kb = KnowledgeBaseService()
        kb_type = getattr(doc, "knowledge_base_type", None) or "calling"
        chat_pid = str(doc.chat_project_id) if getattr(doc, "chat_project_id", None) else None
        product_pid = str(doc.product_project_id) if getattr(doc, "product_project_id", None) else None
        kb.delete_document_embeddings(
            str(tenant_id),
            str(document_id),
            knowledge_base_type=kb_type,
            chat_project_id=chat_pid if kb_type == "chat_support" else None,
            product_project_id=product_pid if kb_type == "ecommerce" else None,
        )
    except Exception:
        pass

    # Delete file
    filepath = os.path.join(UPLOAD_DIR, doc.filename)
    if os.path.exists(filepath):
        os.remove(filepath)

    chat_pid = doc.chat_project_id
    kb_type = getattr(doc, "knowledge_base_type", None) or "calling"
    db.delete(doc)
    db.commit()

    if kb_type == "chat_support" and chat_pid:
        try:
            queue_rebuild_chat_project_kb_profile(str(chat_pid), str(tenant_id))
        except Exception as e:
            logger.warning(
                "KB profile rebuild queue failed after document delete project=%s: %s",
                chat_pid,
                e,
            )


@router.post("/query", response_model=list[KnowledgeBaseResult])
def query_knowledge_base(
    query_data: KnowledgeBaseQuery,
    tenant_id: UUID = Depends(get_current_tenant_id),
):
    """Query the knowledge base for relevant information."""
    from app.services.knowledge_base import KnowledgeBaseService

    try:
        kb = KnowledgeBaseService()
        kb_type = getattr(query_data, "knowledge_base_type", "calling") or "calling"
        chat_pid = str(query_data.chat_project_id) if query_data.chat_project_id else None
        product_pid = str(query_data.product_project_id) if query_data.product_project_id else None
        results = kb.query(
            str(tenant_id),
            query_data.query,
            query_data.top_k,
            knowledge_base_type=kb_type,
            chat_project_id=chat_pid if kb_type == "chat_support" else None,
            product_project_id=product_pid if kb_type == "ecommerce" else None,
        )
        return results
    except ValueError:
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
    except Exception as e:
        logger.error(f"Knowledge base query failed: {e}")
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
