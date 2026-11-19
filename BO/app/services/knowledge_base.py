"""
Knowledge base service using Pinecone for vector storage.
Provides RAG (Retrieval Augmented Generation) capabilities.
"""
import logging
from typing import List
from pinecone import Pinecone, ServerlessSpec

from app.utils.openai_client import openai_client

from app.config import get_settings
from app.schemas.document import KnowledgeBaseResult

logger = logging.getLogger(__name__)
settings = get_settings()

# Embedding dimension - must match your Pinecone index dimension
EMBEDDING_DIMENSION = 1024

# Chat embed/WhatsApp may query only these KB namespaces (policies/FAQ/store docs).
# Product SKUs are NEVER vectorized for chat search - catalog uses Redis cache + DB hydrate.
CHAT_KB_TYPES = frozenset({"chat_support", "ecommerce"})
BLOCKED_KB_TYPES = frozenset({"catalog", "product_catalog", "products"})


class KnowledgeBaseService:
    def __init__(self):
        if not settings.PINECONE_API_KEY:
            logger.error("PINECONE_API_KEY is not configured in .env")
            raise ValueError("Knowledge base is not configured. Please contact your administrator.")
        if not settings.OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY is not configured in .env")
            raise ValueError("Knowledge base is not configured. Please contact your administrator.")

        self.pc = Pinecone(api_key=settings.PINECONE_API_KEY)
        self.openai_client = openai_client()
        self.index_name = settings.PINECONE_INDEX_NAME
        self._ensure_index()

    def _ensure_index(self):
        """Create the Pinecone index if it doesn't exist."""
        existing = [idx.name for idx in self.pc.list_indexes()]
        if self.index_name not in existing:
            self.pc.create_index(
                name=self.index_name,
                dimension=EMBEDDING_DIMENSION,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1"),
            )
            logger.info(f"Created Pinecone index: {self.index_name}")
        self.index = self.pc.Index(self.index_name)

    def _get_namespace(
        self,
        tenant_id: str,
        knowledge_base_type: str = "calling",
        chat_project_id: str | None = None,
        product_project_id: str | None = None,
    ) -> str:
        """Separate namespaces per tenant; chat/product projects get isolated KB namespaces."""
        if knowledge_base_type == "chat_support":
            if chat_project_id:
                return f"tenant_{tenant_id}_chat_{chat_project_id}"
            return f"tenant_{tenant_id}_chat_support"
        if knowledge_base_type == "ecommerce":
            if product_project_id:
                return f"tenant_{tenant_id}_ecommerce_{product_project_id}"
            return f"tenant_{tenant_id}_ecommerce"
        return f"tenant_{tenant_id}"

    def _generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings using OpenAI with dimensions matching Pinecone index."""
        all_embeddings = []
        batch_size = 100
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            response = self.openai_client.embeddings.create(
                model="text-embedding-3-small",
                input=batch,
                dimensions=EMBEDDING_DIMENSION,  # Match Pinecone index dimension
            )
            all_embeddings.extend([item.embedding for item in response.data])
        return all_embeddings

    def store_document_chunks(
        self,
        tenant_id: str,
        document_id: str,
        chunks: List[str],
        source: str,
        knowledge_base_type: str = "calling",
        chat_project_id: str | None = None,
        product_project_id: str | None = None,
    ):
        """Store document chunks with embeddings in Pinecone."""
        if not chunks:
            return

        namespace = self._get_namespace(
            tenant_id, knowledge_base_type, chat_project_id, product_project_id
        )

        # Generate embeddings
        embeddings = self._generate_embeddings(chunks)

        # Prepare vectors for upsert
        vectors = []
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            vector_id = f"{document_id}_{i}"
            vectors.append({
                "id": vector_id,
                "values": embedding,
                "metadata": {
                    "document_id": document_id,
                    "source": source,
                    "chunk_index": i,
                    "text": chunk,
                },
            })

        # Upsert in batches of 100 (Pinecone limit)
        batch_size = 100
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i : i + batch_size]
            self.index.upsert(vectors=batch, namespace=namespace)

        logger.info(
            f"Stored {len(chunks)} chunks for document {document_id} "
            f"in tenant {tenant_id} (namespace: {namespace})"
        )

    @staticmethod
    def assert_chat_kb_type(knowledge_base_type: str) -> None:
        """Reject catalog/product vector namespaces - chat product cards come from DB only."""
        kb_type = (knowledge_base_type or "").strip().lower()
        if kb_type in BLOCKED_KB_TYPES:
            raise ValueError(
                f"Knowledge base type '{knowledge_base_type}' is not allowed for chat. "
                "Product search uses catalog cache, not Pinecone."
            )

    def query_for_chat(
        self,
        tenant_id: str,
        query: str,
        *,
        top_k: int = 5,
        knowledge_base_type: str,
        chat_project_id: str | None = None,
        product_project_id: str | None = None,
    ) -> List[KnowledgeBaseResult]:
        """Query Pinecone for chat policies/FAQ only (chat_support or ecommerce namespaces)."""
        kb_type = (knowledge_base_type or "").strip().lower()
        if kb_type not in CHAT_KB_TYPES:
            raise ValueError(
                f"Chat KB queries must use one of {sorted(CHAT_KB_TYPES)}, got '{knowledge_base_type}'."
            )
        return self.query(
            tenant_id,
            query,
            top_k=top_k,
            knowledge_base_type=kb_type,
            chat_project_id=chat_project_id,
            product_project_id=product_project_id,
        )

    def query(
        self,
        tenant_id: str,
        query: str,
        top_k: int = 5,
        knowledge_base_type: str = "calling",
        chat_project_id: str | None = None,
        product_project_id: str | None = None,
        document_id: str | None = None,
    ) -> List[KnowledgeBaseResult]:
        """Query the knowledge base for relevant information."""
        kb_type = (knowledge_base_type or "").strip().lower()
        if kb_type in BLOCKED_KB_TYPES:
            self.assert_chat_kb_type(knowledge_base_type)
        namespace = self._get_namespace(
            tenant_id, knowledge_base_type, chat_project_id, product_project_id
        )

        # Generate query embedding
        query_embedding = self._generate_embeddings([query])[0]

        query_kwargs: dict = {
            "vector": query_embedding,
            "top_k": top_k,
            "include_metadata": True,
            "namespace": namespace,
        }
        doc_filter = (document_id or "").strip()
        if doc_filter:
            query_kwargs["filter"] = {"document_id": {"$eq": doc_filter}}

        results = self.index.query(**query_kwargs)

        # Format results
        formatted = []
        for match in results.get("matches", []):
            metadata = match.get("metadata", {})
            formatted.append(
                KnowledgeBaseResult(
                    content=metadata.get("text", ""),
                    source=metadata.get("source", "unknown"),
                    score=match.get("score", 0.0),
                )
            )

        return formatted

    def delete_document_embeddings(
        self,
        tenant_id: str,
        document_id: str,
        knowledge_base_type: str = "calling",
        chat_project_id: str | None = None,
        product_project_id: str | None = None,
    ):
        """Delete all embeddings for a specific document."""
        namespace = self._get_namespace(
            tenant_id, knowledge_base_type, chat_project_id, product_project_id
        )
        try:
            self.index.delete(
                filter={"document_id": {"$eq": document_id}},
                namespace=namespace,
            )
            logger.info(
                f"Deleted embeddings for document {document_id} in tenant {tenant_id}"
            )
        except Exception as e:
            logger.error(f"Error deleting embeddings: {e}")
            try:
                ids_to_delete = [f"{document_id}_{i}" for i in range(10000)]
                self.index.delete(ids=ids_to_delete[:1000], namespace=namespace)
            except Exception as e2:
                logger.error(f"Fallback deletion also failed: {e2}")

    def delete_tenant_data(self, tenant_id: str):
        """Delete ALL data for a tenant (used on tenant deletion)."""
        for kb_type in ("calling", "chat_support"):
            namespace = self._get_namespace(tenant_id, kb_type)
            try:
                self.index.delete(delete_all=True, namespace=namespace)
                logger.info(f"Deleted all embeddings for tenant {tenant_id} ({kb_type})")
            except Exception as e:
                logger.error(f"Error deleting tenant data ({kb_type}): {e}")
