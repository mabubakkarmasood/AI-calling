"""The fallback embedding index must be readable by every process, not just the builder."""
import json
import zlib

import pytest

from app.services import catalog_embedding_service as svc


class FakeRedis:
    def __init__(self):
        self.store: dict[str, bytes] = {}

    def set(self, key, value):
        self.store[key] = value if isinstance(value, bytes) else str(value).encode()

    def get(self, key):
        return self.store.get(key)

    def delete(self, *keys):
        for key in keys:
            self.store.pop(key, None)

    def pipeline(self):
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, redis: FakeRedis):
        self.redis = redis
        self.ops: list[tuple[str, bytes]] = []

    def set(self, key, value):
        self.ops.append((key, value))
        return self

    def execute(self):
        for key, value in self.ops:
            self.redis.set(key, value)
        self.ops.clear()


@pytest.fixture
def fake_redis(monkeypatch):
    redis = FakeRedis()
    monkeypatch.setattr(svc, "_get_redis", lambda: redis)
    svc._MEMORY.clear()
    yield redis
    svc._MEMORY.clear()


def _payload(*ids):
    return {
        "version": 1,
        "built_at": 0.0,
        "items": [{"id": pid, "text": pid, "tokens": [pid]} for pid in ids],
    }


def test_index_written_by_one_process_is_readable_by_another(fake_redis):
    svc._store_memory_index("cat-1", _payload("p1", "p2"))

    # Simulate a second process: nothing in local memory, everything in Redis.
    svc._MEMORY.clear()
    loaded = svc._load_memory_index("cat-1")

    assert [item["id"] for item in loaded["items"]] == ["p1", "p2"]


def test_stale_local_copy_is_refreshed_from_redis(fake_redis):
    svc._store_memory_index("cat-1", _payload("p1"))
    local = svc._MEMORY["catalog-embed:cat-1"]

    newer = _payload("p1", "p2")
    blob = zlib.compress(json.dumps({**newer, "stamp": "9999999999.0"}).encode())
    fake_redis.set("catalog-embed:cat-1", blob)
    fake_redis.set("catalog-embed:cat-1:stamp", "9999999999.0")

    loaded = svc._load_memory_index("cat-1")
    assert loaded is not local
    assert [item["id"] for item in loaded["items"]] == ["p1", "p2"]


def test_fresh_local_copy_is_reused_without_decompressing(fake_redis):
    svc._store_memory_index("cat-1", _payload("p1"))
    local = svc._MEMORY["catalog-embed:cat-1"]

    assert svc._load_memory_index("cat-1") is local


def test_drop_clears_both_local_and_shared_copies(fake_redis):
    svc._store_memory_index("cat-1", _payload("p1"))
    svc._drop_memory_index("cat-1")

    assert svc._MEMORY == {}
    assert fake_redis.store == {}
    assert svc._load_memory_index("cat-1") is None


def test_works_without_redis(monkeypatch):
    monkeypatch.setattr(svc, "_get_redis", lambda: None)
    svc._MEMORY.clear()

    svc._store_memory_index("cat-2", _payload("p1"))
    loaded = svc._load_memory_index("cat-2")

    assert [item["id"] for item in loaded["items"]] == ["p1"]
    svc._MEMORY.clear()
