"""
Document processing service.
Handles parsing PDFs, DOCX, TXT, CSV, and XLSX files into text chunks.
"""
import os
import logging
from typing import List

logger = logging.getLogger(__name__)

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "uploads")


class DocumentService:
    def process_document(self, document_id: str, tenant_id: str, db) -> int:
        """Process a document: parse, chunk, embed, and store."""
        from app.models.document import Document
        from app.services.knowledge_base import KnowledgeBaseService

        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise ValueError(f"Document {document_id} not found")

        doc.status = "processing"
        db.commit()

        try:
            # Parse the document
            filepath = os.path.join(UPLOAD_DIR, doc.filename)
            text = self._extract_text(filepath, doc.file_type)

            if not text.strip():
                raise ValueError("Document appears to be empty or unreadable")

            # Chunk the text
            chunks = self._chunk_text(text, chunk_size=500, overlap=50)

            # Store in knowledge base
            kb = KnowledgeBaseService()
            kb_type = getattr(doc, "knowledge_base_type", None) or "calling"
            chat_project_id = str(doc.chat_project_id) if getattr(doc, "chat_project_id", None) else None
            product_project_id = str(doc.product_project_id) if getattr(doc, "product_project_id", None) else None
            kb.store_document_chunks(
                tenant_id=tenant_id,
                document_id=document_id,
                chunks=chunks,
                source=doc.original_filename,
                knowledge_base_type=kb_type,
                chat_project_id=chat_project_id if kb_type == "chat_support" else None,
                product_project_id=product_project_id if kb_type == "ecommerce" else None,
            )

            # Update document status
            doc.status = "ready"
            doc.chunk_count = len(chunks)
            db.commit()

            logger.info(f"Processed document {document_id}: {len(chunks)} chunks")
            return len(chunks)

        except Exception as e:
            doc.status = "failed"
            doc.error_message = str(e)
            db.commit()
            logger.error(f"Failed to process document {document_id}: {e}")
            raise

    def _extract_text(self, filepath: str, file_type: str) -> str:
        """Extract text from a file."""
        if file_type == "pdf":
            return self._extract_pdf(filepath)
        elif file_type == "docx":
            return self._extract_docx(filepath)
        elif file_type == "txt":
            return self._extract_txt(filepath)
        elif file_type == "csv":
            return self._extract_csv(filepath)
        elif file_type in ("xlsx", "xls"):
            return self._extract_xlsx(filepath)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def _extract_pdf(self, filepath: str) -> str:
        """Extract text from a PDF file."""
        import fitz  # PyMuPDF

        text = ""
        with fitz.open(filepath) as pdf:
            for page in pdf:
                text += page.get_text() + "\n"
        return text

    def _extract_docx(self, filepath: str) -> str:
        """Extract text from a DOCX file."""
        from docx import Document as DocxDocument

        doc = DocxDocument(filepath)
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
        return text

    def _extract_txt(self, filepath: str) -> str:
        """Extract text from a TXT file."""
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    def _extract_csv(self, filepath: str) -> str:
        """Extract text from a CSV file. Each row becomes a line of text."""
        import csv

        text = ""
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.reader(f)
            headers = None
            for i, row in enumerate(reader):
                if i == 0:
                    headers = row
                    text += "Columns: " + " | ".join(row) + "\n\n"
                else:
                    if headers:
                        # Format as "column: value" pairs for better AI understanding
                        pairs = [f"{headers[j]}: {row[j]}" for j in range(min(len(headers), len(row))) if row[j].strip()]
                        text += " | ".join(pairs) + "\n"
                    else:
                        text += " | ".join(row) + "\n"
        return text

    def _extract_xlsx(self, filepath: str) -> str:
        """Extract text from an XLSX/XLS file. Reads all sheets."""
        from openpyxl import load_workbook

        text = ""
        wb = load_workbook(filepath, read_only=True, data_only=True)

        for sheet_name in wb.sheetnames:
            sheet = wb[sheet_name]
            text += f"\n--- Sheet: {sheet_name} ---\n\n"

            headers = None
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                # Convert None values to empty strings
                row_values = [str(cell) if cell is not None else "" for cell in row]

                # Skip completely empty rows
                if not any(v.strip() for v in row_values):
                    continue

                if i == 0:
                    headers = row_values
                    text += "Columns: " + " | ".join(row_values) + "\n\n"
                else:
                    if headers:
                        pairs = [f"{headers[j]}: {row_values[j]}" for j in range(min(len(headers), len(row_values))) if row_values[j].strip()]
                        text += " | ".join(pairs) + "\n"
                    else:
                        text += " | ".join(row_values) + "\n"

        wb.close()
        return text

    def _chunk_text(self, text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
        """Split text into overlapping chunks."""
        words = text.split()
        chunks = []
        start = 0

        while start < len(words):
            end = start + chunk_size
            chunk = " ".join(words[start:end])
            if chunk.strip():
                chunks.append(chunk.strip())
            start = end - overlap

        return chunks
