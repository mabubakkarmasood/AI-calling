"""Tests for product import, HTML strip, currency, and catalog limits."""
from app.services.currency_service import convert_amount, currency_for_country
from app.services.product_import import (
    apply_product_mapping,
    fallback_map_product_columns,
    strip_html_text,
)
from app.services.products_catalog_limits import cap_import_batch


MOLAKO_HEADERS = [
    "id", "category_id", "Product Name", "slug", "sku",
    "Short Description", "Long Description", "price", "currency",
    "image small", "image medium", "image full",
]

MOLAKO_ROW = {
    "id": "5847",
    "Product Name": "Test Perfume EDP 100ML",
    "Short Description": "<p>Short <strong>desc</strong></p>",
    "Long Description": "<p>Long <strong>description</strong> with HTML</p>",
    "price": "18000",
    "currency": "PKR",
    "image full": "https://example.com/images/products/full/test.jpg",
    "image medium": "https://example.com/images/products/medium/test.jpg",
}


class TestStripHtml:
    def test_strips_tags(self):
        assert strip_html_text("<p>Hello <strong>world</strong></p>") == "Hello world"


class TestMolakoMapping:
    def test_maps_name_price_image_full(self):
        mapping = fallback_map_product_columns(MOLAKO_HEADERS)
        assert mapping.get("Product Name") == "name"
        assert mapping.get("price") == "price"
        assert mapping.get("image full") == "image_url"
        assert "image medium" not in mapping

    def test_applies_html_strip_on_import(self):
        mapping = fallback_map_product_columns(MOLAKO_HEADERS)
        products = apply_product_mapping([MOLAKO_ROW], mapping)
        assert len(products) == 1
        assert products[0]["name"] == "Test Perfume EDP 100ML"
        assert "<p>" not in (products[0].get("description") or "")
        assert products[0]["image_url"] == "https://example.com/images/products/full/test.jpg"
        assert products[0]["price"] == 18000.0


class TestCurrency:
    def test_country_currency(self):
        assert currency_for_country("PK") == "PKR"
        assert currency_for_country("US") == "USD"

    def test_convert_usd_to_pkr(self):
        result = convert_amount(100, "USD", "PKR")
        assert result is not None
        assert result > 100


class TestImportCap:
    def test_cap_150_to_100(self):
        rows = [{"name": f"P{i}"} for i in range(150)]
        batch, skipped = cap_import_batch(rows, 0, 100)
        assert len(batch) == 100
        assert skipped == 50
