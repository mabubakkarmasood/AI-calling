"""Unit tests for product CSV/XLSX import."""
import pytest

from app.services.product_import import (
    apply_product_mapping,
    import_patch_for_existing_row,
    map_product_columns,
    normalize_color_hex,
    parse_upload_file,
    product_variant_key,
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

    def test_fills_color_size_cup_from_title_when_columns_empty(self):
        rows = [{"name": "Lace Bra 36D – Black", "price": "10"}]
        products = apply_product_mapping(rows, {"name": "name", "price": "price"})
        assert products[0]["color"] == "black"
        assert products[0]["size"] == "36"
        assert products[0]["cup_size"] == "D"

    def test_keeps_mapped_variant_columns(self):
        rows = [{"name": "Nighty Set – Red", "color": "Blue", "price": "10"}]
        products = apply_product_mapping(
            rows, {"name": "name", "color": "color", "price": "price"},
        )
        assert products[0]["color"] == "Blue"


class TestProductVariantKey:
    def test_different_cup_same_band_are_distinct(self):
        assert product_variant_key("Comfort Bra", "Nude", "34", "C") != product_variant_key(
            "Comfort Bra", "Nude", "34", "D"
        )

    def test_cup_optional_for_apparel(self):
        assert product_variant_key("Classic Tee", "Navy", "M", None) == "classic tee|navy|m|"


class TestCupSizeImport:
    def test_maps_cup_size_column(self):
        csv = b"""name,color,size,cup_size,price
Comfort Bra,Nude,34,C,39.99
Classic Tee,Navy,M,,24.99
"""
        headers, rows = parse_upload_file(csv, "products.csv")
        mapping = map_product_columns(headers)
        products = apply_product_mapping(rows, mapping)
        assert products[0]["cup_size"] == "C"
        assert products[1].get("cup_size") in (None, "")


class TestDiscountPriceImport:
    def test_maps_discount_price_column(self):
        csv = b"""name,price,discount_price,currency
Widget,1500,1400,PKR
"""
        headers, rows = parse_upload_file(csv, "products.csv")
        mapping = map_product_columns(headers)
        assert mapping.get("discount_price") == "discount_price"
        products = apply_product_mapping(rows, mapping)
        assert products[0]["price"] == 1500
        assert products[0]["discount_price"] == 1400

    def test_sale_price_maps_to_discount_price(self):
        mapping = map_product_columns(["Product Name", "Sale Price", "List Price"])
        assert mapping["Sale Price"] == "discount_price"
        assert mapping["List Price"] == "price"


class TestColorHexImport:
    def test_normalize_color_hex(self):
        assert normalize_color_hex("#dc2626") == "#DC2626"
        assert normalize_color_hex("DC2626") == "#DC2626"
        assert normalize_color_hex("#f00") == "#FF0000"
        assert normalize_color_hex("foo") is None

    def test_maps_color_hex_column(self):
        csv = b"""name,color,color_hex,size,price
Classic Tee,Navy,#1E3A5F,M,24.99
"""
        headers, rows = parse_upload_file(csv, "products.csv")
        mapping = map_product_columns(headers)
        products = apply_product_mapping(rows, mapping)
        assert products[0]["color_hex"] == "#1E3A5F"


class TestMetaKeywordsImport:
    def test_maps_keywords_column(self):
        csv = b"""name,keywords,price
Office Chair,desk, gift for dad,120
"""
        headers, rows = parse_upload_file(csv, "products.csv")
        mapping = map_product_columns(headers)
        assert mapping["keywords"] == "meta_keywords"
        products = apply_product_mapping(rows, mapping)
        assert "desk" in (products[0].get("meta_keywords") or "")


class TestImportPatchExistingRow:
    def test_updates_meta_keywords_on_duplicate_row(self):
        patch = import_patch_for_existing_row(
            {"meta_keywords": "perfume, men, edt"},
            existing_brand="PACO ROBANNE",
            existing_meta=None,
        )
        assert patch["meta_keywords"] == "perfume, men, edt"

    def test_skips_meta_when_unchanged(self):
        patch = import_patch_for_existing_row(
            {"meta_keywords": "perfume, men"},
            existing_brand="PACO ROBANNE",
            existing_meta="perfume, men",
        )
        assert "meta_keywords" not in patch

    def test_fills_brand_only_when_empty(self):
        patch = import_patch_for_existing_row(
            {"brand": "PACO ROBANNE", "meta_keywords": "cologne"},
            existing_brand=None,
            existing_meta="cologne",
        )
        assert patch == {"brand": "PACO ROBANNE"}
