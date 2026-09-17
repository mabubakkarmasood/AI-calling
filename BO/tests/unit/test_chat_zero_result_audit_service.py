"""Tests for zero-result catalog audit matching."""
from uuid import uuid4

from app.models.product import Product
from app.services.chat_zero_result_audit_service import _catalog_search_count


class _FakeQuery:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def all(self):
        return self._rows


class _FakeDB:
    def __init__(self, products):
        self._products = products

    def query(self, model):
        if model is Product:
            return _FakeQuery(self._products)
        return _FakeQuery([])


def test_catalog_audit_prefers_bra_over_mascara_for_bra_query():
    catalog_id = uuid4()
    bra = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="SilkSoft Comfort Bra Black 34C",
        category="Lingerie",
        brand="SilkSoft",
        is_active=True,
    )
    mascara = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="L'Oréal Paris Makeup Panorama Black Mascara",
        category="Makeup",
        brand="L'Oréal",
        is_active=True,
    )
    db = _FakeDB([bra, mascara])
    count, samples = _catalog_search_count(
        db,
        catalog_id,
        "black bra; no specific size or color mentioned",
    )
    assert count >= 1
    assert any("bra" in name.lower() for name in samples)
    assert not any("mascara" in name.lower() for name in samples)


def test_catalog_audit_does_not_match_chocolate_hair_color_for_kitkat():
    catalog_id = uuid4()
    hair = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Loreal Paris Excellence Creme - 6.7 Chocolate Brown Hair Color",
        category="Hair Color",
        brand="L'Oréal",
        is_active=True,
    )
    db = _FakeDB([hair])
    count, samples = _catalog_search_count(
        db,
        catalog_id,
        "price details for kitkat chocolate",
    )
    assert count == 0
    assert samples == []
