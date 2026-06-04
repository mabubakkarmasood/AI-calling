"""Unit tests for usage_log full module catalog snapshot helpers."""
from app.services.usage_log_order_service import thin_rates_from_catalog_snapshot


def test_thin_rates_from_catalog_snapshot_empty():
    assert thin_rates_from_catalog_snapshot({}) == {}
    assert thin_rates_from_catalog_snapshot(None) == {}
    assert thin_rates_from_catalog_snapshot({"features": {}}) == {}


def test_thin_rates_from_catalog_snapshot_maps_pricing():
    catalog = {
        "snapshot_version": 1,
        "features": {
            "outbound_calling": {
                "price_unit": "per_call",
                "base_price_usd": 1.5,
                "individual_price_usd": 0.03,
                "label": "Outbound",
            }
        },
    }
    thin = thin_rates_from_catalog_snapshot(catalog)
    assert thin == {
        "outbound_calling": {
            "price_unit": "per_call",
            "base_price_usd": 1.5,
            "individual_price_usd": 0.03,
        }
    }
