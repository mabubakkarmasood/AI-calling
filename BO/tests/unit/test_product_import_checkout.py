"""Product import column mapping for Buy now fields."""
from app.services.product_import import EXACT_HEADER_MAP, apply_product_mapping, fallback_map_product_columns


def test_exact_header_map_includes_store_product_id():
    assert EXACT_HEADER_MAP["product id"] == "store_product_id"
    assert EXACT_HEADER_MAP["store url"] == "store_url"


def test_fallback_map_store_product_id_column():
    headers = ["Product Name", "Product ID", "Product URL", "Price"]
    mapping = fallback_map_product_columns(headers)
    assert mapping.get("Product ID") == "store_product_id"
    assert mapping.get("Product URL") == "store_url"


def test_apply_mapping_store_fields():
    rows = [{"SKU": "x", "Product ID": "1759", "Link": "https://store.com/p/1", "Title": "Serum"}]
    mapping = {"Title": "name", "Product ID": "store_product_id", "Link": "store_url"}
    products = apply_product_mapping(rows, mapping)
    assert products[0]["store_product_id"] == "1759"
    assert products[0]["store_url"] == "https://store.com/p/1"
