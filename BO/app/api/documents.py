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

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.get("", response_model=DocumentListResponse)
def list_documents(
    knowledge_base_type: str | None = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """List documents. Optionally filter by knowledge_base_type (calling | chat_support)."""
    from sqlalchemy import or_
    q = db.query(Document).filter(Document.tenant_id == tenant_id)
    if knowledge_base_type == "calling":
        q = q.filter(or_(Document.knowledge_base_type == "calling", Document.knowledge_base_type.is_(None)))
    elif knowledge_base_type == "chat_support":
        q = q.filter(Document.knowledge_base_type == "chat_support")
    docs = q.order_by(Document.created_at.desc()).all()
    return DocumentListResponse(
        documents=[DocumentResponse.model_validate(d) for d in docs],
        total=len(docs),
    )


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    knowledge_base_type: str = Form("calling"),  # calling | chat_support
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Upload a document for the knowledge base."""
    kb_type = (knowledge_base_type or "calling").strip().lower()
    if kb_type not in ("calling", "chat_support"):
        raise HTTPException(status_code=400, detail="knowledge_base_type must be calling or chat_support")

    feature_key = "knowledge_base_calling" if kb_type == "calling" else "knowledge_base_chat"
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
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Process the document synchronously (counted via ORM rows per knowledge_base_type)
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
        kb.delete_document_embeddings(str(tenant_id), str(document_id), knowledge_base_type=kb_type)
    except Exception:
        pass

    # Delete file
    filepath = os.path.join(UPLOAD_DIR, doc.filename)
    if os.path.exists(filepath):
        os.remove(filepath)

    db.delete(doc)
    db.commit()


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
        results = kb.query(str(tenant_id), query_data.query, query_data.top_k, knowledge_base_type=kb_type)
        return results
    except ValueError:
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
    except Exception as e:
        logger.error(f"Knowledge base query failed: {e}")
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
