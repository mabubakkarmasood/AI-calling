"""Tests for Alpha / Beta / Gemma catalog search routing."""
import pytest

from app.services.catalog_search_router import (
    SEARCH_MODE_ALPHA,
    SEARCH_MODE_BETA,
    SEARCH_MODE_GEMMA,
    classify_search_mode,
    classify_search_mode_from_analysis,
    should_skip_analyze_llm,
    should_use_semantic_search,
)


class _Analysis:
    def __init__(self, **kwargs):
        for key, val in kwargs.items():
            setattr(self, key, val)


@pytest.mark.parametrize(
    "message,expected",
    [
        ("nighty", SEARCH_MODE_ALPHA),
        ("red lipstick", SEARCH_MODE_GEMMA),
        ("bra 36 d", SEARCH_MODE_GEMMA),
        ("versace 90ml", SEARCH_MODE_GEMMA),
        ("gift for my wife", SEARCH_MODE_BETA),
        ("my lips are dry do you have something", SEARCH_MODE_BETA),
        ("perfume for her", SEARCH_MODE_BETA),
        ("hair serum", SEARCH_MODE_ALPHA),
    ],
)
def test_classify_search_mode(message, expected):
    assert classify_search_mode(message) == expected


def test_classify_search_mode_from_analysis_gemma():
    analysis = _Analysis(
        query_style="product_name",
        search_intent="red nighty",
        variant_color="red",
        variant_size="",
        variant_cup_size="",
    )
    assert classify_search_mode_from_analysis(analysis, "red nighty") == SEARCH_MODE_GEMMA


def test_classify_search_mode_from_analysis_beta():
    analysis = _Analysis(
        query_style="problem",
        search_intent="gift for wife",
        variant_color="",
        variant_size="",
        variant_cup_size="",
    )
    assert classify_search_mode_from_analysis(analysis, "gift for my wife") == SEARCH_MODE_BETA


def test_classify_search_mode_from_analysis_alpha():
    analysis = _Analysis(
        query_style="product_name",
        search_intent="hair serum",
        variant_color="",
        variant_size="",
        variant_cup_size="",
    )
    assert classify_search_mode_from_analysis(analysis, "hair serum") == SEARCH_MODE_ALPHA


def test_catalog_enabled_never_skips_analyze_llm():
    assert should_skip_analyze_llm(
        "nighty",
        catalog_enabled=True,
        search_mode=SEARCH_MODE_ALPHA,
    ) is False


def test_no_catalog_skips_analyze_llm():
    assert should_skip_analyze_llm(
        "nighty",
        catalog_enabled=False,
        search_mode=SEARCH_MODE_ALPHA,
    ) is True


def test_semantic_only_for_beta():
    assert should_use_semantic_search(SEARCH_MODE_BETA) is True
    assert should_use_semantic_search(SEARCH_MODE_ALPHA) is False
    assert should_use_semantic_search(SEARCH_MODE_GEMMA) is False
