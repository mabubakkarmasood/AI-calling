"""Tests for catalog search term expansion (dictionary only)."""
from uuid import uuid4

from app.services.catalog_search_expansion_service import (
    dictionary_search_terms,
    expand_product_search_terms,
    merge_search_terms,
)


def test_merge_search_terms_dedupes():
    assert merge_search_terms(["hair", "serum"], ["hair", "oil"]) == ["hair", "serum", "oil"]


def test_dictionary_search_terms_when_sell_word_matches(monkeypatch):
    catalog_id = uuid4()

    def _fake_dict(_cid):
        return {"sell_keywords": ["nighty", "nightie", "sleepwear"]}

    monkeypatch.setattr(
        "app.services.catalog_search_expansion_service.get_catalog_dictionary",
        _fake_dict,
    )
    terms = dictionary_search_terms("red nighty", catalog_id)
    assert "nighty" in terms
    assert "nightie" in terms


def test_expand_product_search_terms_uses_dictionary_not_humanization(monkeypatch):
    catalog_id = uuid4()

    monkeypatch.setattr(
        "app.services.catalog_search_expansion_service.get_catalog_dictionary",
        lambda _cid: {"sell_keywords": ["serum"]},
    )
    terms = expand_product_search_terms(
        "hair serum",
        project_id=uuid4(),
        catalog_id=catalog_id,
    )
    assert "hair" in terms
    assert "serum" in terms
