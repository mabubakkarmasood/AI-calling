"""Unit tests for product CSV/XLSX import."""
import pytest

from app.services.product_import import (
    apply_product_mapping,
    map_product_columns,
    parse_upload_file,
)


SAMPLE_CSV = b"""name,description,price,currency,category,image_url,is_active,sort_order
Basic Plan,Monthly subscription,29.99,USD,Plans,https://example.com/a.png,true,1
Pro Plan,Advanced features,79.99,USD,Plans,,true,2
"""

CUSTOM_HEADERS_CSV = b"""Product Name,Unit Price,Category,Active
Widget A,19.99,Hardware,yes
Widget B,9.50,Hardware,1
"""


class TestParseUploadFile:
    def test_parse_csv(self):
        headers, rows = parse_upload_file(SAMPLE_CSV, "products.csv")
        assert "name" in headers
        assert len(rows) == 2
        assert rows[0]["name"] == "Basic Plan"

    def test_unsupported_format(self):
        with pytest.raises(ValueError, match="Only CSV"):
            parse_upload_file(b"data", "products.txt")


class TestMapProductColumns:
    def test_standard_headers(self):
        mapping = map_product_columns(["name", "description", "price", "currency", "category"])
        assert mapping["name"] == "name"
        assert mapping["price"] == "price"

    def test_flexible_headers(self):
        mapping = map_product_columns(["Product Name", "Unit Price", "Category", "Active"])
        assert mapping["Product Name"] == "name"
        assert mapping["Unit Price"] == "price"
        assert mapping["Category"] == "category"
        assert mapping["Active"] == "is_active"


class TestApplyProductMapping:
    def test_maps_and_defaults(self):
        headers, rows = parse_upload_file(SAMPLE_CSV, "products.csv")
        mapping = map_product_columns(headers)
        products = apply_product_mapping(rows, mapping)
        assert len(products) == 2
        assert products[0]["name"] == "Basic Plan"
        assert products[0]["price"] == 29.99
        assert products[0]["currency"] == "USD"

    def test_flexible_mapping(self):
        headers, rows = parse_upload_file(CUSTOM_HEADERS_CSV, "products.csv")
        mapping = map_product_columns(headers)
        products = apply_product_mapping(rows, mapping)
        assert len(products) == 2
        assert products[0]["name"] == "Widget A"
        assert products[0]["price"] == 19.99
        assert products[0]["is_active"] is True

    def test_skips_rows_without_name(self):
        rows = [{"name": "", "price": "5.00"}, {"name": "Valid", "price": "1.00"}]
        mapping = {"name": "name", "price": "price"}
        products = apply_product_mapping(rows, mapping)
        assert len(products) == 1
        assert products[0]["name"] == "Valid"
