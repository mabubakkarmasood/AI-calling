"""Celery tasks for catalog cache and embedding rebuilds.

Rebuilds read every product of a catalog and can call OpenAI/Pinecone, so they
must never run inside a web process - one rebuild would block every request
served by that uvicorn worker.
"""
import logging
from uuid import UUID

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="catalog.rebuild_cache", bind=True, max_retries=1)
def rebuild_catalog_cache_task(self, catalog_id: str, cache_only: bool = False):
    from app.database import SessionLocal
    from app.services.catalog_cache_service import (
        build_catalog_cache,
        rebuild_catalog_cache,
        save_catalog_cache,
    )

    db = SessionLocal()
    try:
        if cache_only:
            data = build_catalog_cache(db, UUID(catalog_id))
            save_catalog_cache(data)
        else:
            data = rebuild_catalog_cache(db, UUID(catalog_id), embeddings_async=False)
        return {"catalog_id": catalog_id, "products": len(data.items)}
    except Exception as e:
        logger.error("Catalog cache rebuild failed for %s: %s", catalog_id, e)
        raise self.retry(exc=e, countdown=30)
    finally:
        db.close()


@celery_app.task(name="catalog.rebuild_from_db", bind=True, max_retries=1)
def rebuild_catalog_from_db_task(self, catalog_id: str):
    """Rebuild the in-memory catalog index from the database after import or live API changes."""
    from app.database import SessionLocal
    from app.services.catalog_cache_service import rebuild_catalog_cache_from_db

    db = SessionLocal()
    try:
        # Already on a worker, so build embeddings here instead of re-queueing.
        return rebuild_catalog_cache_from_db(db, UUID(catalog_id), embeddings_async=False)
    except Exception as e:
        logger.error("Catalog rebuild-from-db failed for %s: %s", catalog_id, e)
        raise self.retry(exc=e, countdown=30)
    finally:
        db.close()


@celery_app.task(name="catalog.rebuild_embeddings", bind=True, max_retries=1)
def rebuild_catalog_embeddings_task(self, catalog_id: str):
    from app.database import SessionLocal
    from app.services.catalog_embedding_service import rebuild_catalog_embeddings

    db = SessionLocal()
    try:
        return rebuild_catalog_embeddings(db, UUID(catalog_id))
    except Exception as e:
        logger.error("Catalog embedding rebuild failed for %s: %s", catalog_id, e)
        raise self.retry(exc=e, countdown=60)
    finally:
        db.close()


@celery_app.task(name="catalog.backfill_categories", bind=True, max_retries=0)
def backfill_catalog_categories_task(self, catalog_id: str, overwrite: bool = False):
    """Derive categories from product names, then rebuild so search picks them up."""
    from app.database import SessionLocal
    from app.services.catalog_category_inference import backfill_catalog_categories

    db = SessionLocal()
    try:
        result = backfill_catalog_categories(db, UUID(catalog_id), overwrite=overwrite)
        if result.get("updated"):
            from app.services.catalog_cache_service import rebuild_catalog_cache_from_db

            rebuild_catalog_cache_from_db(db, UUID(catalog_id), embeddings_async=False)
        return result
    except Exception as e:
        logger.error("Category backfill failed for %s: %s", catalog_id, e)
        raise
    finally:
        db.close()


def queue_category_backfill(catalog_id, *, overwrite: bool = False) -> bool:
    try:
        backfill_catalog_categories_task.delay(str(catalog_id), overwrite)
        return True
    except Exception as e:
        logger.warning("Could not queue category backfill for %s: %s", catalog_id, e)
        return False


@celery_app.task(name="catalog.update_product_embedding", bind=True, max_retries=1)
def update_product_embedding_task(
    self,
    catalog_id: str,
    product_id: str,
    row: dict | None = None,
    remove: bool = False,
):
    from app.services.catalog_embedding_service import (
        delete_catalog_product_embedding,
        upsert_catalog_product_embedding,
    )

    try:
        if remove:
            delete_catalog_product_embedding(catalog_id, product_id)
        elif row:
            upsert_catalog_product_embedding(catalog_id, product_id, row)
    except Exception as e:
        logger.warning(
            "Embedding update failed for %s/%s: %s", catalog_id, product_id, e
        )
        raise self.retry(exc=e, countdown=30)


def queue_product_embedding_update(
    catalog_id,
    product_id: str,
    *,
    row: dict | None = None,
    remove: bool = False,
) -> bool:
    try:
        update_product_embedding_task.delay(str(catalog_id), str(product_id), row, remove)
        return True
    except Exception as e:
        logger.warning("Could not queue embedding update for %s: %s", product_id, e)
        return False


def queue_catalog_rebuild(catalog_id, *, cache_only: bool = False) -> bool:
    """Hand a rebuild to Celery. Returns False when the broker is unreachable."""
    try:
        rebuild_catalog_cache_task.delay(str(catalog_id), cache_only)
        return True
    except Exception as e:
        logger.warning("Could not queue catalog rebuild for %s: %s", catalog_id, e)
        return False


def queue_catalog_rebuild_from_db(catalog_id) -> bool:
    try:
        rebuild_catalog_from_db_task.delay(str(catalog_id))
        return True
    except Exception as e:
        logger.warning("Could not queue catalog rebuild-from-db for %s: %s", catalog_id, e)
        return False


def queue_catalog_embeddings_rebuild(catalog_id) -> bool:
    try:
        rebuild_catalog_embeddings_task.delay(str(catalog_id))
        return True
    except Exception as e:
        logger.warning("Could not queue catalog embedding rebuild for %s: %s", catalog_id, e)
        return False
