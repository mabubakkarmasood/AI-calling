"""Unit tests for catalog dictionary service."""
from uuid import uuid4

from app.services.catalog_dictionary_service import (
    expand_message_for_catalog_search,
    match_except_niche,
    normalize_dictionary,
)


def test_normalize_dictionary_merges_legacy_phrase_rewrites():
    data = normalize_dictionary({
        "sell_keywords": ["nighty", "nightie"],
        "phrase_rewrites": ["make up", "body lotion"],
        "except_keywords": ["After Shave"],
    })
    assert "nighty" in data["sell_keywords"]
    assert "make up" in data["sell_keywords"]
    assert "body lotion" in data["sell_keywords"]
    assert "after shave" in data["except_keywords"]


def test_expand_message_for_catalog_search(monkeypatch):
    catalog_id = uuid4()

    def fake_get(_cid):
        return {
            "sell_keywords": ["nighty", "nightie", "night dress"],
            "except_keywords": [],
        }

    monkeypatch.setattr(
        "app.services.catalog_dictionary_service.get_catalog_dictionary",
        fake_get,
    )
    out = expand_message_for_catalog_search("red nighty please", catalog_id)
    assert "nightie" in out
    assert "night dress" in out


def test_match_except_niche(monkeypatch):
    catalog_id = uuid4()

    def fake_get(_cid):
        return {
            "sell_keywords": [],
            "except_keywords": ["after shave", "baby care"],
        }

    monkeypatch.setattr(
        "app.services.catalog_dictionary_service.get_catalog_dictionary",
        fake_get,
    )
    assert match_except_niche("do you sell after shave?", catalog_id) == "after shave"
    assert match_except_niche("nighty set", catalog_id) is None
