"""Tests for Buy now link attachment (product store URL)."""
from uuid import uuid4

from app.models.product import Product
from app.models.product_project import ProductProject
from app.services.support_chat_service import _attach_checkout_urls


def _catalog(**kwargs) -> ProductProject:
    c = ProductProject(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Store",
        store_domain="molako.com",
        whatsapp_buy_now_enabled=True,
        buy_now_button_label="Buy now",
    )
    for k, v in kwargs.items():
        setattr(c, k, v)
    return c


class _FakeQuery:
    def __init__(self, obj):
        self._obj = obj

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._obj


class _FakeDB:
    def __init__(self, catalog, product):
        self.catalog = catalog
        self.product = product

    def query(self, model):
        if model.__name__ == "ProductProject":
            return _FakeQuery(self.catalog)
        if model.__name__ == "Product":
            return _FakeQuery(self.product)
        return _FakeQuery(None)


def test_attach_buy_now_uses_store_url():
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Serum",
        store_url="https://www.molako.com/product/serum",
    )
    catalog = _catalog()
    db = _FakeDB(catalog, product)
    items = [{"id": str(product.id), "name": product.name, "store_url": product.store_url}]

    out = _attach_checkout_urls(db, catalog.id, items, channel="whatsapp")

    assert out[0]["checkout_url"] == "https://www.molako.com/product/serum"
    assert out[0]["buy_now_label"] == "Buy now"
    assert out[0].get("checkout_method") is None


def test_attach_buy_now_same_for_embed():
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Serum",
        store_url="https://www.molako.com/product/serum",
    )
    catalog = _catalog()
    db = _FakeDB(catalog, product)
    items = [{"id": str(product.id), "name": product.name, "store_url": product.store_url}]

    out = _attach_checkout_urls(db, catalog.id, items, channel="embed")

    assert out[0]["checkout_url"] == "https://www.molako.com/product/serum"
    assert out[0]["buy_now_label"] == "Buy now"


def test_attach_skips_when_buy_now_disabled():
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Serum",
        store_url="https://www.molako.com/product/serum",
    )
    catalog = _catalog(whatsapp_buy_now_enabled=False)
    db = _FakeDB(catalog, product)
    items = [{"id": str(product.id), "name": product.name, "store_url": product.store_url}]

    out = _attach_checkout_urls(db, catalog.id, items, channel="embed")

    assert "checkout_url" not in out[0]
    assert "buy_now_label" not in out[0]


def test_attach_skips_when_no_store_url():
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Serum",
        store_url=None,
    )
    catalog = _catalog()
    db = _FakeDB(catalog, product)
    items = [{"id": str(product.id), "name": product.name}]

    out = _attach_checkout_urls(db, catalog.id, items, channel="embed")

    assert "checkout_url" not in out[0]
    assert "buy_now_label" not in out[0]
