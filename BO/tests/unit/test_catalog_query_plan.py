"""Query plan: type vs filters, fuzzy types, and title-derived variants."""
from uuid import uuid4

from app.models.product import Product
from app.services.catalog_cache_service import (
    build_catalog_cache,
    collect_candidate_indices,
    expand_search_tokens,
)
from app.services.catalog_query_plan import (
    ambiguous_color_is_product_form,
    cup_in_title,
    expand_type_tokens,
    fill_variants_from_title,
    parse_variants_from_text,
    type_tokens_equivalent,
)
from app.services.support_chat_service import (
    QueryAnalysis,
    _apply_shopping_fallback,
    _can_skip_analyze_llm,
    _enrich_query_analysis,
    _heuristic_variant_from_message,
    search_catalog_products,
)
from tests.unit.test_support_chat_products import _FakeDB


def test_parse_red_nighty_splits_color_from_type():
    color, size, cup = parse_variants_from_text("red nighty")
    assert color == "red"
    assert size == ""
    assert cup == ""


def test_parse_bra_36_d_and_glued_36d():
    assert parse_variants_from_text("bra 36 d") == ("", "36", "D")
    assert parse_variants_from_text("36d bra") == ("", "36", "D")
    assert parse_variants_from_text("36 D") == ("", "36", "D")
    # Spaced band+cup without bra context stays a model-number-style title query.
    assert parse_variants_from_text("widget 32 B") == ("", "", "")


def test_d_in_gold_or_edp_is_not_a_cup():
    assert cup_in_title("D", "Gold EDP 90ML") is False
    assert cup_in_title("D", "Red Cotton Nighty") is False
    assert cup_in_title("D", "Lace Bra 36D") is True
    assert cup_in_title("D", "Bra 36 D Black") is True


def test_nighty_fuzzy_matches_catalog_types_not_midnight():
    assert type_tokens_equivalent("nighty", "nightie") is True
    assert type_tokens_equivalent("nighty", "nightdress") is True
    assert type_tokens_equivalent("nightie", "nightdress") is True
    assert type_tokens_equivalent("nighty", "midnight") is False
    assert type_tokens_equivalent("night", "nightdress") is False
    vocab = {"nighty", "nightdress", "midnight", "hair"}
    expanded = expand_type_tokens(["nightie"], vocab)
    assert "nighty" in expanded
    assert "nightdress" in expanded
    assert "midnight" not in expanded


def test_fill_variants_from_title_uses_trailing_color_and_band_cup():
    color, size, cup = fill_variants_from_title("Nighty Set – Red")
    assert color == "red"
    assert size == ""
    assert cup == ""
    color, size, cup = fill_variants_from_title("Lace Bra 36D Black")
    assert color == "black"
    assert size == "36"
    assert cup == "D"
    # BB Cream must not become color=cream.
    color, _, _ = fill_variants_from_title("BB Cream SPF 20")
    assert color != "cream"


def test_fill_does_not_overwrite_csv_columns():
    color, size, cup = fill_variants_from_title(
        "Nighty Set – Red", color="Black", size="M", cup_size="C",
    )
    assert (color, size, cup) == ("Black", "M", "C")


def test_collect_candidate_indices_does_not_substring_or_first_n():
    catalog_id = uuid4()
    nighty = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Cotton Nighty",
        is_active=True,
    )
    midnight = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Midnight Hair Color",
        is_active=True,
    )
    cache = build_catalog_cache(_FakeDB([midnight, nighty]), catalog_id)
    # Token miss: no substring into Midnight, no first-N dump.
    assert collect_candidate_indices(cache, search_tokens=["telescope"]) == []
    hits = collect_candidate_indices(cache, search_tokens=["nighty"])
    names = [cache.items[i].name for i in hits]
    assert names == ["Cotton Nighty"]


def test_search_nighty_and_nightie_and_red_nighty():
    catalog_id = uuid4()
    products = [
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Cotton Nighty", is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Silk Nightie", is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Satin Nighty Set – Red", is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Midnight Hair Color", is_active=True,
        ),
    ]
    db = _FakeDB(products)
    nighty_hits = search_catalog_products(db, catalog_id, "nighty")
    names = {p["name"] for p in nighty_hits}
    assert "Cotton Nighty" in names
    assert "Silk Nightie" in names
    assert "Midnight Hair Color" not in names

    nightie_hits = search_catalog_products(db, catalog_id, "nightie")
    nightie_names = {p["name"] for p in nightie_hits}
    assert "Cotton Nighty" in nightie_names or "Silk Nightie" in nightie_names
    assert "Midnight Hair Color" not in nightie_names

    red = search_catalog_products(db, catalog_id, "red nighty")
    assert len(red) >= 1
    assert all("Red" in (p["name"] or "") or (p.get("color") or "").lower() == "red" for p in red)
    assert all("Midnight" not in (p["name"] or "") for p in red)


def test_search_bra_36_d_does_not_return_straps_when_no_36():
    catalog_id = uuid4()
    products = [
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Bra Extender Hook", is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Bra Strap Clear", is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Lace Bra Black", is_active=True,
        ),
    ]
    db = _FakeDB(products)
    out = search_catalog_products(db, catalog_id, "bra 36 d")
    assert out == []


def test_search_bra_36d_matches_title_band_cup():
    catalog_id = uuid4()
    fit = Product(
        id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
        name="Lace Bra 36D", is_active=True,
    )
    strap = Product(
        id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
        name="Bra Strap Clear", is_active=True,
    )
    db = _FakeDB([fit, strap])
    out = search_catalog_products(db, catalog_id, "bra 36 d")
    assert [p["name"] for p in out] == ["Lace Bra 36D"]


def test_show_more_keeps_last_search_terms():
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["maybelline", "foundation"],
        beta_search_terms=["maybelline", "foundation"],
        variant_color="",
    )
    out = _apply_shopping_fallback("show more", analysis, catalog_enabled=True)
    assert out.product_search_terms == ["maybelline", "foundation"]
    ctx = {
        "last_search": {
            "product_search_terms": ["maybelline", "foundation"],
            "variant_color": "",
            "search_intent": "maybelline foundation",
        }
    }
    enriched = _enrich_query_analysis(
        "show more",
        QueryAnalysis(search_catalog=True),
        shopping_context=ctx,
        catalog_enabled=True,
    )
    assert enriched.product_search_terms == ["maybelline", "foundation"]


def test_catalog_queries_always_run_analyze_llm():
    """Analyze runs for every catalog project; only catalog-less projects skip it."""
    vocab = {"nighty", "bra", "foundation"}
    for message in ("nighty", "bra 36 d", "gift for my wife"):
        assert _can_skip_analyze_llm(
            message, catalog_enabled=True, catalog_vocab=vocab,
        ) is False
    assert _can_skip_analyze_llm(
        "nighty", catalog_enabled=False, catalog_vocab=vocab,
    ) is True


def test_cache_fills_empty_color_from_title():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nighty Set – Red",
        color="",
        size="",
        is_active=True,
    )
    cache = build_catalog_cache(_FakeDB([product]), catalog_id)
    assert cache.items[0].color == "red"


def test_heuristic_wrapper_uses_query_plan():
    assert _heuristic_variant_from_message("red nighty") == ("red", "", "")
    assert _heuristic_variant_from_message("serum 90 ml")[1] == "90 ml"


def test_hand_cream_is_not_color_cream():
    color, _, _ = parse_variants_from_text("hand cream Eveline Cosmetics")
    assert color != "cream"
    assert ambiguous_color_is_product_form("cream", "hand cream Eveline Cosmetics") is True
    assert parse_variants_from_text("cream dress")[0] == "cream"
    assert parse_variants_from_text("lipstick in cream")[0] == "cream"


def test_white_bralette_does_not_return_whitening_cream():
    catalog_id = uuid4()
    products = [
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Eveline White Prestige 4D Whitening Hand Cream – 100 ml",
            is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Johnson White Cosmetics Whitening Bleaching Serum 50ml",
            is_active=True,
        ),
        Product(
            id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
            name="Dr.Rashel Whitening Fade Spots Serum for White Skin - 50ml",
            is_active=True,
        ),
    ]
    db = _FakeDB(products)
    out = search_catalog_products(db, catalog_id, "white bralette")
    assert out == []


def test_prestige_hand_cream_beats_unrelated_hand_nail_cream():
    catalog_id = uuid4()
    prestige = Product(
        id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
        name="Eveline White Prestige 4D Whitening Hand Cream – 100 ml",
        is_active=True,
    )
    nail = Product(
        id=uuid4(), tenant_id=uuid4(), product_project_id=catalog_id,
        name="Eveline Cosmetics Extra Soft Hand & Nail Cream-Concentrate",
        is_active=True,
    )
    db = _FakeDB([prestige, nail])
    out = search_catalog_products(db, catalog_id, "Eveline White Prestige hand cream")
    names = [p["name"] for p in out]
    assert names
    assert names[0] == prestige.name
    assert nail.name not in names
