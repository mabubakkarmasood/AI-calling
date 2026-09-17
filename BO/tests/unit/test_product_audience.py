"""Unit tests for product audience helpers."""
from app.services.product_audience import (
    default_exclude_terms_for_audience,
    derive_audience_from_text,
    normalize_audience,
    resolve_product_audience,
    wanted_audience_from_message,
)


def test_normalize_audience_aliases():
    assert normalize_audience("Male") == "men"
    assert normalize_audience("women") == "women"


def test_derive_audience_from_title():
    assert derive_audience_from_text("Dolce Perfume For Men 100ml") == "men"
    assert derive_audience_from_text("Calvin Klein Euphoria for Women") == "women"
    assert derive_audience_from_text("Afnan 9PM EDP Unisex") == "unisex"


def test_resolve_prefers_explicit_column():
    assert resolve_product_audience("kids", "Perfume For Men", "") == "kids"


def test_wanted_audience_from_message():
    assert wanted_audience_from_message("perfume for her", "") == "women"
    assert wanted_audience_from_message("perfume for my father", "") == "men"


def test_default_exclude_terms_for_women():
    terms = default_exclude_terms_for_audience("women")
    assert "male" in terms
    assert "homme" in terms
