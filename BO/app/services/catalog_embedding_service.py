"""Per-catalog semantic retrieval index (memory_id = catalog UUID).

Vectors live in Pinecone namespace ``catalog-{id}`` when configured; otherwise an
in-memory token index is used so dev/tests work without Pinecone.
"""
from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.product_project import ProductProject

logger = logging.getLogger(__name__)

_EMBEDDING_VERSION = 1
_EMBED_PREFIX = "catalog-embed:"
_MEMORY: dict[str, dict[str, Any]] = {}
_pinecone_index = None
_pinecone_init = False
_embed_rebuild_locks: dict[str, threading.Lock] = {}
_redis_client = None
_redis_init_done = False

_STOP = frozenset({
    "the", "for", "and", "with", "from", "that", "this", "have", "your", "you",
})


def _catalog_namespace(catalog_id: UUID | str) -> str:
    return f"catalog-{catalog_id}"


def _memory_key(catalog_id: UUID | str) -> str:
    return f"{_EMBED_PREFIX}{catalog_id}"


def _get_redis():
    """Shared store for the fallback index so every process sees the same data.

    Without it the index only exists in whichever process built it - which is
    never the web process now that rebuilds run in Celery.
    """
    global _redis_client, _redis_init_done
    if _redis_init_done:
        return _redis_client
    _redis_init_done = True
    try:
        import redis

        client = redis.from_url(
            get_settings().REDIS_URL,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        client.ping()
        _redis_client = client
    except Exception as exc:
        logger.info("Redis unavailable for catalog embeddings (%s); using per-process index", exc)
        _redis_client = None
    return _redis_client


def _redis_keys(catalog_id: UUID | str) -> tuple[str, str]:
    key = _memory_key(catalog_id)
    return key, f"{key}:stamp"


def _store_memory_index(catalog_id: UUID | str, payload: dict[str, Any]) -> None:
    payload["stamp"] = f"{time.time():.6f}"
    _MEMORY[_memory_key(catalog_id)] = payload
    client = _get_redis()
    if not client:
        return
    data_key, stamp_key = _redis_keys(catalog_id)
    try:
        import zlib

        blob = zlib.compress(json.dumps(payload).encode("utf-8"))
        pipe = client.pipeline()
        pipe.set(data_key, blob)
        pipe.set(stamp_key, payload["stamp"])
        pipe.execute()
    except Exception:
        logger.debug("Could not persist catalog embedding index for %s", catalog_id, exc_info=True)


def _load_memory_index(catalog_id: UUID | str) -> dict[str, Any] | None:
    key = _memory_key(catalog_id)
    local = _MEMORY.get(key)
    client = _get_redis()
    if not client:
        return local

    data_key, stamp_key = _redis_keys(catalog_id)
    try:
        remote_stamp = client.get(stamp_key)
    except Exception:
        return local
    if remote_stamp is None:
        return local
    remote_stamp = remote_stamp.decode() if isinstance(remote_stamp, bytes) else str(remote_stamp)
    if local and local.get("stamp") == remote_stamp:
        return local

    try:
        import zlib

        blob = client.get(data_key)
        if not blob:
            return local
        payload = json.loads(zlib.decompress(blob).decode("utf-8"))
    except Exception:
        logger.debug("Could not read catalog embedding index for %s", catalog_id, exc_info=True)
        return local
    _MEMORY[key] = payload
    return payload


def _drop_memory_index(catalog_id: UUID | str) -> None:
    _MEMORY.pop(_memory_key(catalog_id), None)
    client = _get_redis()
    if not client:
        return
    try:
        client.delete(*_redis_keys(catalog_id))
    except Exception:
        logger.debug("Could not clear catalog embedding index for %s", catalog_id, exc_info=True)


def _product_embed_text(row: dict[str, Any]) -> str:
    parts = [
        row.get("brand") or "",
        row.get("name") or "",
        row.get("category") or "",
        row.get("description") or "",
        row.get("audience") or "",
        row.get("color") or "",
        row.get("size") or "",
        row.get("cup_size") or "",
        row.get("meta_keywords") or "",
    ]
    return " ".join(str(p).strip() for p in parts if p).strip()


def _tokenize(text: str) -> set[str]:
    return {
        t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower())
        if t not in _STOP
    }


def _get_pinecone_index():
    global _pinecone_index, _pinecone_init
    if _pinecone_init:
        return _pinecone_index
    _pinecone_init = True
    settings = get_settings()
    if not settings.PINECONE_API_KEY:
        return None
    try:
        from pinecone import Pinecone

        pc = Pinecone(api_key=settings.PINECONE_API_KEY)
        _pinecone_index = pc.Index(settings.PINECONE_INDEX_NAME)
    except Exception as exc:
        logger.warning("Pinecone unavailable for catalog embeddings: %s", exc)
        _pinecone_index = None
    return _pinecone_index


def _openai_embeddings(texts: list[str], *, batch_size: int = 200) -> list[list[float]] | None:
    settings = get_settings()
    if not settings.OPENAI_API_KEY or not texts:
        return None
    try:
        from app.utils.openai_client import openai_client

        client = openai_client(timeout=60.0)
        out: list[list[float]] = []
        for i in range(0, len(texts), batch_size):
            chunk = texts[i : i + batch_size]
            response = client.embeddings.create(
                model="text-embedding-3-small",
                input=chunk,
                dimensions=1024,
            )
            out.extend(item.embedding for item in response.data)
        return out
    except Exception as exc:
        logger.warning("OpenAI embeddings failed: %s", exc)
        return None


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def rebuild_catalog_embeddings(
    db: Session,
    catalog_id: UUID,
    *,
    cache_data: Any | None = None,
) -> dict[str, Any]:
    """Rebuild per-catalog retrieval index from cache rows."""
    key = str(catalog_id)
    lock = _embed_rebuild_locks.setdefault(key, threading.Lock())
    if not lock.acquire(blocking=False):
        logger.info("Embedding rebuild already in progress for %s; skipping duplicate", catalog_id)
        return {"skipped": True, "product_count": 0}

    try:
        return _rebuild_catalog_embeddings_locked(db, catalog_id, cache_data=cache_data)
    finally:
        lock.release()


def _rebuild_catalog_embeddings_locked(
    db: Session,
    catalog_id: UUID,
    *,
    cache_data: Any | None = None,
) -> dict[str, Any]:
    if cache_data is None:
        from app.services.catalog_cache_service import ensure_catalog_cache

        cache_data = ensure_catalog_cache(db, catalog_id)

    rows: list[dict[str, Any]] = []
    for idx, _item in enumerate(cache_data.items):
        row = cache_data.row_dict(idx)
        text = _product_embed_text(row)
        if not text:
            continue
        rows.append({"id": row["id"], "text": text, "tokens": _tokenize(text)})

    vectors: list[list[float]] | None = None
    if rows:
        vectors = _openai_embeddings([r["text"] for r in rows])

    mem_items: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        item = {"id": row["id"], "text": row["text"], "tokens": list(row["tokens"])}
        if vectors and i < len(vectors):
            item["vector"] = vectors[i]
        mem_items.append(item)

    _store_memory_index(
        catalog_id,
        {
            "version": _EMBEDDING_VERSION,
            "built_at": time.time(),
            "items": mem_items,
        },
    )

    pinecone_used = False
    index = _get_pinecone_index()
    if index and vectors and len(vectors) == len(rows):
        namespace = _catalog_namespace(catalog_id)
        try:
            index.delete(delete_all=True, namespace=namespace)
        except Exception:
            pass
        batch: list[dict[str, Any]] = []
        for row, vec in zip(rows, vectors):
            batch.append({
                "id": str(row["id"]),
                "values": vec,
                "metadata": {"text": row["text"][:1000]},
            })
        for i in range(0, len(batch), 100):
            index.upsert(vectors=batch[i : i + 100], namespace=namespace)
        pinecone_used = True

    meta = {
        "version": _EMBEDDING_VERSION,
        "product_count": len(mem_items),
        "pinecone": pinecone_used,
        "embedded_at": time.time(),
    }
    project = db.query(ProductProject).filter(ProductProject.id == catalog_id).first()
    if project:
        project.catalog_last_embedded_at = datetime.utcnow()
        project.catalog_embedding_meta = json.dumps(meta)
        db.commit()

    logger.info(
        "Rebuilt catalog embeddings for %s (%d products, pinecone=%s)",
        catalog_id,
        len(mem_items),
        pinecone_used,
    )
    return meta


def _memory_search(catalog_id: UUID | str, query: str, *, top_k: int = 80) -> list[str]:
    payload = _load_memory_index(catalog_id)
    if not payload or not payload.get("items"):
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return []

    query_vec: list[float] | None = None
    vecs = _openai_embeddings([query])
    if vecs:
        query_vec = vecs[0]

    scored: list[tuple[float, str]] = []
    for item in payload["items"]:
        score = 0.0
        item_tokens = set(item.get("tokens") or [])
        if q_tokens and item_tokens:
            overlap = len(q_tokens & item_tokens) / max(len(q_tokens), 1)
            score += overlap * 2.0
        if query_vec and item.get("vector"):
            score += _cosine(query_vec, item["vector"]) * 3.0
        if score > 0:
            scored.append((score, str(item["id"])))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [pid for _, pid in scored[:top_k]]


def query_catalog_embeddings(
    catalog_id: UUID | str,
    message: str,
    *,
    search_intent: str = "",
    top_k: int = 80,
) -> list[str]:
    """Return product IDs ranked by semantic relevance for this catalog only."""
    query = " ".join(filter(None, [message.strip(), search_intent.strip()])).strip()
    if not query:
        return []

    index = _get_pinecone_index()
    if index and get_settings().OPENAI_API_KEY:
        vecs = _openai_embeddings([query])
        if vecs:
            try:
                result = index.query(
                    vector=vecs[0],
                    top_k=min(top_k, 100),
                    namespace=_catalog_namespace(catalog_id),
                    include_metadata=False,
                )
                matches = getattr(result, "matches", None) or result.get("matches", [])
                ids = [str(m.id if hasattr(m, "id") else m.get("id")) for m in matches]
                if ids:
                    return ids
            except Exception:
                logger.debug("Pinecone catalog query failed, using memory fallback", exc_info=True)

    return _memory_search(catalog_id, query, top_k=top_k)


def invalidate_catalog_embeddings(catalog_id: UUID | str | None) -> None:
    if not catalog_id:
        return
    _drop_memory_index(catalog_id)
    index = _get_pinecone_index()
    if index:
        try:
            index.delete(delete_all=True, namespace=_catalog_namespace(catalog_id))
        except Exception:
            logger.debug("Pinecone catalog namespace delete failed", exc_info=True)


def upsert_catalog_product_embedding(
    catalog_id: UUID | str,
    product_id: str,
    row: dict[str, Any],
) -> None:
    """Upsert one product vector without rebuilding the whole catalog index."""
    text = _product_embed_text(row)
    pid = str(product_id)
    if not text:
        delete_catalog_product_embedding(catalog_id, pid)
        return

    vectors = _openai_embeddings([text])
    tokens = list(_tokenize(text))
    payload = _load_memory_index(catalog_id)
    item = {"id": pid, "text": text, "tokens": tokens}
    if vectors:
        item["vector"] = vectors[0]

    if payload and payload.get("items"):
        items = payload["items"]
        replaced = False
        for i, existing in enumerate(items):
            if str(existing.get("id")) == pid:
                items[i] = item
                replaced = True
                break
        if not replaced:
            items.append(item)
        _store_memory_index(catalog_id, payload)
    else:
        _store_memory_index(
            catalog_id,
            {
                "version": _EMBEDDING_VERSION,
                "built_at": time.time(),
                "items": [item],
            },
        )

    index = _get_pinecone_index()
    if index and vectors:
        try:
            index.upsert(
                vectors=[{
                    "id": pid,
                    "values": vectors[0],
                    "metadata": {"text": text[:1000]},
                }],
                namespace=_catalog_namespace(catalog_id),
            )
        except Exception:
            logger.warning("Pinecone single-product upsert failed for %s", pid, exc_info=True)


def delete_catalog_product_embedding(catalog_id: UUID | str, product_id: str) -> None:
    """Remove one product from the embedding index."""
    pid = str(product_id)
    payload = _load_memory_index(catalog_id)
    if payload and payload.get("items"):
        payload["items"] = [i for i in payload["items"] if str(i.get("id")) != pid]
        _store_memory_index(catalog_id, payload)

    index = _get_pinecone_index()
    if index:
        try:
            index.delete(ids=[pid], namespace=_catalog_namespace(catalog_id))
        except Exception:
            logger.debug("Pinecone single-product delete failed for %s", pid, exc_info=True)


def schedule_catalog_product_embedding_update(
    catalog_id: UUID | str,
    product_id: str,
    *,
    row: dict[str, Any] | None = None,
    remove: bool = False,
    reembed: bool = True,
) -> None:
    """Update or remove one catalog embedding without blocking the caller."""
    if not remove and (not reembed or not row):
        return

    cid = str(catalog_id)
    pid = str(product_id)

    try:
        from app.workers.catalog_worker import queue_product_embedding_update

        if queue_product_embedding_update(cid, pid, row=row, remove=remove):
            return
    except Exception:
        logger.debug("Celery unavailable for embedding update; using a thread", exc_info=True)

    def _run() -> None:
        try:
            if remove:
                delete_catalog_product_embedding(cid, pid)
            elif row:
                upsert_catalog_product_embedding(cid, pid, row)
        except Exception:
            logger.warning("Background embedding update failed for %s/%s", cid, pid, exc_info=True)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
