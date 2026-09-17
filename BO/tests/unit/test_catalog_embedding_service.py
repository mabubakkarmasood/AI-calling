"""Unit tests for per-catalog embedding memory index."""
from uuid import uuid4

from app.services.catalog_embedding_service import (
    _memory_search,
    _product_embed_text,
    rebuild_catalog_embeddings,
)


class _FakeCache:
    def __init__(self, row_dicts):
        self.rows = row_dicts
        self.items = list(range(len(row_dicts)))

    def row_dict(self, idx):
        return self.rows[idx]


class _FakeDB:
    def __init__(self):
        self.committed = 0

    def query(self, model):
        return self

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return None

    def commit(self):
        self.committed += 1


def test_product_embed_text_includes_audience():
    text = _product_embed_text({
        "name": "Red Nighty",
        "category": "Nightwear",
        "audience": "women",
        "description": "Silk",
    })
    assert "women" in text
    assert "Nighty" in text


def test_product_embed_text_includes_brand():
    text = _product_embed_text({
        "brand": "Garnier",
        "name": "Hair Serum",
        "category": "Hair",
    })
    assert "Garnier" in text
    assert "Hair Serum" in text


def test_memory_search_prefers_matching_tokens():
    catalog_id = uuid4()
    from app.services import catalog_embedding_service as svc

    svc._MEMORY[svc._memory_key(catalog_id)] = {
        "version": 1,
        "items": [
            {"id": "a", "text": "women perfume edp floral gift", "tokens": ["women", "perfume", "edp", "gift"]},
            {"id": "b", "text": "men cologne for him", "tokens": ["men", "cologne", "him"]},
        ],
    }
    ids = _memory_search(catalog_id, "perfume gift for her women", top_k=5)
    assert ids[0] == "a"


def test_rebuild_catalog_embeddings_memory_index():
    catalog_id = uuid4()
    cache = _FakeCache([
        {"id": "p1", "name": "Hair Serum", "description": "frizz", "category": "Hair", "audience": "women"},
        {"id": "p2", "name": "Men Cologne", "description": "", "category": "Perfume", "audience": "men"},
    ])
    db = _FakeDB()
    meta = rebuild_catalog_embeddings(db, catalog_id, cache_data=cache)
    assert meta["product_count"] == 2
