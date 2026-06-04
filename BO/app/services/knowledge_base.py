"""
Knowledge base service using Pinecone for vector storage.
Provides RAG (Retrieval Augmented Generation) capabilities.
"""
import logging
from typing import List
from pinecone import Pinecone, ServerlessSpec
from openai import OpenAI

from app.config import get_settings
from app.schemas.document import KnowledgeBaseResult

logger = logging.getLogger(__name__)
settings = get_settings()

# Embedding dimension - must match your Pinecone index dimension
EMBEDDING_DIMENSION = 1024


class KnowledgeBaseService:
    def __init__(self):
        if not settings.PINECONE_API_KEY:
            logger.error("PINECONE_API_KEY is not configured in .env")
            raise ValueError("Knowledge base is not configured. Please contact your administrator.")
        if not settings.OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY is not configured in .env")
            raise ValueError("Knowledge base is not configured. Please contact your administrator.")

        self.pc = Pinecone(api_key=settings.PINECONE_API_KEY)
        self.openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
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

    def _get_namespace(self, tenant_id: str, knowledge_base_type: str = "calling") -> str:
        """Each tenant has separate namespaces: calling (AI phone calls) and chat_support (embed chatbot)."""
        if knowledge_base_type == "chat_support":
            return f"tenant_{tenant_id}_chat_support"
        return f"tenant_{tenant_id}"  # calling (legacy/default)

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
    ):
        """Store document chunks with embeddings in Pinecone."""
        if not chunks:
            return

        namespace = self._get_namespace(tenant_id, knowledge_base_type)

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

    def query(
        self,
        tenant_id: str,
        query: str,
        top_k: int = 5,
        knowledge_base_type: str = "calling",
    ) -> List[KnowledgeBaseResult]:
        """Query the knowledge base for relevant information."""
        namespace = self._get_namespace(tenant_id, knowledge_base_type)

        # Generate query embedding
        query_embedding = self._generate_embeddings([query])[0]

        # Query Pinecone
        results = self.index.query(
            vector=query_embedding,
            top_k=top_k,
            include_metadata=True,
            namespace=namespace,
        )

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

    def delete_document_embeddings(self, tenant_id: str, document_id: str, knowledge_base_type: str = "calling"):
        """Delete all embeddings for a specific document."""
        namespace = self._get_namespace(tenant_id, knowledge_base_type)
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
