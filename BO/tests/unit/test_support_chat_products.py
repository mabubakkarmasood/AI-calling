"""Product catalog search and LLM query analysis for support chat."""
import json
from uuid import uuid4

from app.models.product import Product
from app.services.support_chat_service import (
    QueryAnalysis,
    _build_search_plan,
    _format_products_context_for_llm,
    _heuristic_variant_from_message,
    _name_terms_for_variant_search,
    _normalize_search_terms,
    _parse_query_analysis,
    _score_product_match,
    _score_cache_item,
    _size_filter_matches,
    _title_match_score,
    _variant_combo_score,
    _apply_audience_hints,
    _cup_matches,
    _item_variant_matches,
    _should_use_semantic_search,
    refers_to_recent_product,
    search_catalog_products,
    should_search_catalog,
    wants_product_showcase,
)


def test_parse_query_analysis_json():
    raw = json.dumps({
        "search_docs": False,
        "search_catalog": True,
        "product_search_terms": ["bra"],
        "variant_color": "Red",
        "variant_size": "34",
        "variant_cup_size": "C",
        "docs_query": "",
        "refers_recent_product": False,
        "showcase_all_products": False,
        "category_filter": "",
        "price_min": None,
        "price_max": None,
    })
    parsed = _parse_query_analysis(raw)
    assert parsed is not None
    assert parsed.search_catalog is True
    assert parsed.product_search_terms == ["bra"]
    assert parsed.variant_size == "34"
    assert parsed.variant_cup_size == "C"


def test_build_search_plan_phrase_and_words():
    phrases, words = _build_search_plan(["hair serum"])
    assert "hair serum" in phrases
    assert "hair" in words
    assert "serum" in words


def test_build_search_plan_drops_single_letter_tokens():
    _, words = _build_search_plan(["widget", "34", "c"])
    assert "c" not in words
    assert "34" in words
    assert "widget" in words


def test_heuristic_variant_does_not_parse_combined_size_letters():
    _, size, cup = _heuristic_variant_from_message("I need a widget 34 C")
    assert size == ""
    assert cup == ""


def test_heuristic_variant_volume_90_ml():
    _, size, cup = _heuristic_variant_from_message("serum 90 ml")
    assert size == "90 ml"
    assert cup == ""


def test_search_catalog_serum_90_ml():
    catalog_id = uuid4()
    serum_90 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Glow Vitamin Serum",
        size="90 ml",
        is_active=True,
    )
    serum_50 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Glow Vitamin Serum",
        size="50 ml",
        is_active=True,
    )
    db = _FakeDB([serum_90, serum_50])
    out = search_catalog_products(
        db,
        catalog_id,
        "Glow Vitamin Serum 90 ml",
        search_terms=["glow", "vitamin", "serum", "90", "ml"],
    )
    assert len(out) == 1
    assert out[0]["size"] == "90 ml"


def test_search_catalog_perfume_90_ml_llm_driven():
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Luxury Perfume",
        size="90 ml",
        is_active=True,
    )
    other = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Luxury Perfume",
        size="50 ml",
        is_active=True,
    )
    db = _FakeDB([perfume, other])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["perfume"],
        variant_size="90 ml",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume 90 ml",
        search_terms=["perfume"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert out[0]["size"] == "90 ml"


def test_search_catalog_perfume_for_girlfriend_edp_in_name():
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre Flowers & Flames EDP Florale 90ML",
        category=None,
        is_active=True,
    )
    db = _FakeDB([perfume])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["edp"],
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume for girlfriend",
        search_terms=["edp"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert "YSL" in out[0]["name"]


def test_beta_search_excludes_body_wash_for_perfume():
    catalog_id = uuid4()
    body_wash = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Lux Clear Glow Body Wash 5X Energizing Grapefruit Fragrance 450ml",
        is_active=True,
    )
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre Flowers EDP Florale 90ML",
        is_active=True,
    )
    db = _FakeDB([body_wash, perfume])
    analysis = QueryAnalysis(
        search_catalog=True,
        beta_search_terms=["edp"],
        alpha_search_terms=["fragrance", "edp"],
        beta_match_mode="any",
        search_intent="women's perfume; not body wash",
        exclude_title_terms=["men", "body", "wash"],
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume for her",
        search_terms=["edp"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert "EDP" in out[0]["name"]
    assert "Body Wash" not in out[0]["name"]


def test_exclude_title_terms_filters_wrong_audience():
    catalog_id = uuid4()
    mens = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Paco Rabanne 1 Million EDT Men Spray 200ml",
        is_active=True,
    )
    womens = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre Flowers EDP Florale 90ML",
        is_active=True,
    )
    db = _FakeDB([mens, womens])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["edp"],
        search_intent="women's fragrance; not men's",
        exclude_title_terms=["men"],
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume for her",
        search_terms=["edp"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert "YSL" in out[0]["name"]
    assert "Men" not in out[0]["name"]


def test_exclude_men_does_not_reject_womens_in_title():
    from app.services.support_chat_service import _item_excluded_by_title_terms

    item = {"name": "Anil Womens Cotton Maternity Nursing Bra", "category": "Bras"}
    assert not _item_excluded_by_title_terms(item, ["men", "male", "homme"])
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre Flowers EDP 90ML",
        is_active=True,
    )
    db = _FakeDB([perfume])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["edp"],
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume for girlfriend",
        search_terms=["edp"],
        analysis=analysis,
    )
    assert len(out) == 1
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre Flowers EDP 90ML",
        category="Perfume",
        is_active=True,
    )
    db = _FakeDB([perfume])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["edp"],
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume for her",
        search_terms=["edp"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert "YSL" in out[0]["name"]


def test_search_catalog_perfume_90ml_in_product_name():
    catalog_id = uuid4()
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Oud Perfume 90ml",
        size=None,
        is_active=True,
    )
    db = _FakeDB([perfume])
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume 90 ml",
        search_terms=["perfume"],
    )
    assert len(out) == 1
    assert "Perfume" in out[0]["name"]
    _, size, cup = _heuristic_variant_from_message("Nighty Set size L")
    assert size == "L"
    assert cup == ""


def test_heuristic_variant_apparel_size_large():
    _, size, _ = _heuristic_variant_from_message("nighty set in large")
    assert size == "L"


def test_name_terms_exclude_size_stopword():
    terms = _name_terms_for_variant_search(
        ["nighty", "set", "size", "l"],
        color=None,
        size="L",
        cup=None,
    )
    assert terms == ["nighty", "set"]


def test_size_filter_matches_large_alias():
    p = Product(id=uuid4(), tenant_id=uuid4(), name="Nighty Set", size="Large")
    assert _size_filter_matches("L", p)
    assert _size_filter_matches("large", p)


def test_search_catalog_nighty_set_size_l():
    catalog_id = uuid4()
    nighty_l = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nighty Set",
        size="L",
        color="Black",
        is_active=True,
    )
    nighty_m = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nighty Set",
        size="M",
        color="Black",
        is_active=True,
    )
    other = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Silk Robe",
        size="L",
        is_active=True,
    )
    db = _FakeDB([nighty_l, nighty_m, other])
    out = search_catalog_products(
        db,
        catalog_id,
        "Nighty Set size L",
        search_terms=["nighty", "set", "size", "l"],
    )
    assert len(out) == 1
    assert out[0]["name"] == "Nighty Set"
    assert out[0]["size"] == "L"


def test_search_catalog_nighty_set_size_l_no_match_returns_empty():
    catalog_id = uuid4()
    nighty_m = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nighty Set",
        size="M",
        is_active=True,
    )
    db = _FakeDB([nighty_m])
    out = search_catalog_products(
        db,
        catalog_id,
        "Nighty Set size L",
        search_terms=["nighty", "set"],
    )
    assert out == []


def test_search_catalog_nighty_set_color_then_size():
    catalog_id = uuid4()
    match = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nighty Set",
        size="L",
        color="Red",
        is_active=True,
    )
    wrong_color = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nighty Set",
        size="L",
        color="Black",
        is_active=True,
    )
    db = _FakeDB([match, wrong_color])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["nighty", "set"],
        variant_size="L",
        variant_color="Red",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "Nighty Set size L red",
        search_terms=["nighty", "set"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert out[0]["color"] == "Red"
    assert out[0]["size"] == "L"


def test_name_terms_exclude_size_and_cup():
    terms = _name_terms_for_variant_search(
        ["bra", "34", "c"],
        color=None,
        size="34",
        cup="C",
    )
    assert terms == ["bra"]


def test_title_match_tiers_multi_word():
    from app.services.support_chat_service import (
        _TITLE_TIER_ALPHA_FIRST,
        _TITLE_TIER_ALPHA_SECOND,
        _TITLE_TIER_BETA,
        _ensure_search_phrases,
        _title_search_tier,
        _word_in_title,
    )

    phrases, words = _ensure_search_phrases(["hair", "serum"], [])
    assert _title_search_tier("Hair Growth Serum", phrases, words) == _TITLE_TIER_BETA
    assert _title_search_tier("Hair Color", phrases, words) == _TITLE_TIER_ALPHA_FIRST
    assert _title_search_tier("Vitamin Serum", phrases, words) == _TITLE_TIER_ALPHA_SECOND


def test_ensure_search_phrases_does_not_reinject_color():
    from app.services.support_chat_service import _ensure_search_phrases

    phrases, words = _ensure_search_phrases(["bralette"], [], "white bralette")
    assert words == ["bralette"]
    joined = " ".join(phrases)
    assert "white" not in joined
    assert all("white" not in p.split() for p in phrases)


def test_bra_word_boundary_not_braun_or_brazilian():
    from app.services.support_chat_service import _word_in_title

    assert not _word_in_title("bra", "Braun Silk Epilator")
    assert not _word_in_title("bra", "Brazilian Keratin Shampoo")
    assert _word_in_title("bra", "Anil Nursing Bra Cotton")


def test_title_match_single_word():
    assert _title_match_score("Vitamin Serum", [], ["serum"]) > 0
    assert _title_match_score("Hair Color", [], ["serum"]) == 0


def test_nursing_bra_returns_only_nursing_match():
    catalog_id = uuid4()
    nursing = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Anil Womens Cotton Maternity Front Opening Nursing Bra – 3424",
        is_active=True,
    )
    braun = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Braun Silk Epilator For Legs",
        is_active=True,
    )
    generic = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="IFG X-Over Bra",
        is_active=True,
    )
    db = _FakeDB([nursing, braun, generic])
    out = search_catalog_products(
        db,
        catalog_id,
        "nursing bra",
        search_terms=["nursing", "bra"],
        analysis=QueryAnalysis(
            search_catalog=True,
            product_search_terms=["nursing", "bra"],
            beta_search_terms=["nursing", "bra"],
        ),
    )
    assert len(out) == 1
    assert "Nursing Bra" in out[0]["name"]


def test_augment_search_terms_from_message_keeps_all_words():
    from app.services.support_chat_service import _augment_search_terms_from_message

    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["bra"],
        beta_search_terms=["bra"],
    )
    out = _augment_search_terms_from_message("nursing bra", analysis)
    assert "nursing" in out.product_search_terms
    assert "bra" in out.product_search_terms


def test_heuristic_variant_detects_color():
    from app.services.support_chat_service import _heuristic_variant_from_message

    assert _heuristic_variant_from_message("acme widget red") == ("red", "", "")
    assert _heuristic_variant_from_message("show me a black jacket") == ("black", "", "")


def test_heuristic_variant_ignores_model_numbers():
    from app.services.support_chat_service import _heuristic_variant_from_message

    assert _heuristic_variant_from_message("Acme Widget 001 Deluxe") == ("", "", "")
    assert _heuristic_variant_from_message("Flourish 18501 jacket") == ("", "", "")


def test_heuristic_variant_does_not_treat_digits_as_size():
    from app.services.support_chat_service import _heuristic_variant_from_message

    assert _heuristic_variant_from_message("widget 32 B") == ("", "", "")
    assert _heuristic_variant_from_message("widget 34c") == ("", "34", "C")
    assert _heuristic_variant_from_message("bra 36 d") == ("", "36", "D")
    assert _heuristic_variant_from_message("36d bra") == ("", "36", "D")


def test_refers_recent_with_new_product_terms_runs_real_search():
    # Fault B: LLM may set refers_recent_product on a fresh product query.
    # A message with its own product words must search, not echo the recent SKU.
    catalog_id = uuid4()
    recent = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Night Cream",
        is_active=True,
    )
    serum = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Vitamin C Serum",
        is_active=True,
    )
    db = _FakeDB([recent, serum])
    out = search_catalog_products(
        db,
        catalog_id,
        "vitamin serum",
        recent_product_ids=[str(recent.id)],
        refers_recent_product=True,
        search_terms=["vitamin", "serum"],
    )
    assert len(out) == 1
    assert out[0]["name"] == "Vitamin C Serum"


def test_is_problem_style_query_and_llm_terms():
    from app.services.support_chat_service import (
        QueryAnalysis,
        _is_problem_style_query,
        _resolve_search_words,
    )

    analysis = QueryAnalysis(
        query_style="problem",
        beta_search_terms=["lipstick", "lip", "balm"],
        product_search_terms=["lipstick", "lip", "balm"],
    )
    assert _is_problem_style_query("my lips are dry do you have something", analysis) is True
    phrases, words = _resolve_search_words(
        "my lips are dry",
        analysis,
        color=None,
        size=None,
        cup=None,
    )
    assert "lipstick" in words or "lip" in words or "balm" in words
    assert "dry" not in words


def test_blossom_bra_returns_both_skus():
    catalog_id = uuid4()
    b1 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="IFG Blossom 001 Lace Bra",
        is_active=True,
    )
    b2 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="IFG Blossom 002 Lace Bra",
        is_active=True,
    )
    lotion = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Body Luxuries Cherry Blossom Body Lotion",
        is_active=True,
    )
    db = _FakeDB([b1, b2, lotion])
    out = search_catalog_products(
        db,
        catalog_id,
        "blossom bra",
        search_terms=["blossom", "bra"],
        analysis=QueryAnalysis(
            search_catalog=True,
            product_search_terms=["blossom", "bra"],
            beta_search_terms=["blossom", "bra"],
        ),
    )
    assert len(out) == 2
    names = " ".join(p["name"] for p in out)
    assert "Blossom" in names
    assert "Lotion" not in names


def test_search_catalog_hair_serum_excludes_partial_matches():
    catalog_id = uuid4()
    hair_color = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Professional Hair Color",
        is_active=True,
    )
    hair_serum = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Hair Growth Serum",
        is_active=True,
    )
    vitamin_serum = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Vitamin C Serum",
        is_active=True,
    )
    db = _FakeDB([hair_color, hair_serum, vitamin_serum])
    out = search_catalog_products(
        db,
        catalog_id,
        "hair serum",
        search_terms=["hair", "serum"],
    )
    assert len(out) == 1
    assert out[0]["name"] == "Hair Growth Serum"


def test_search_catalog_serum_only_shows_all_serums():
    catalog_id = uuid4()
    products = [
        Product(
            id=uuid4(),
            tenant_id=uuid4(),
            product_project_id=catalog_id,
            name="Vitamin C Serum",
            is_active=True,
        ),
        Product(
            id=uuid4(),
            tenant_id=uuid4(),
            product_project_id=catalog_id,
            name="Hair Growth Serum",
            is_active=True,
        ),
        Product(
            id=uuid4(),
            tenant_id=uuid4(),
            product_project_id=catalog_id,
            name="Hair Color",
            is_active=True,
        ),
    ]
    db = _FakeDB(products)
    out = search_catalog_products(db, catalog_id, "serum", search_terms=["serum"])
    assert len(out) == 2
    names = {p["name"] for p in out}
    assert "Vitamin C Serum" in names
    assert "Hair Growth Serum" in names
    assert "Hair Color" not in names


def test_normalize_search_terms_from_llm():
    assert "night" in _normalize_search_terms(["night cream"])
    assert "cream" in _normalize_search_terms(["night cream"])
    assert _normalize_search_terms([]) == []


def test_search_catalog_uses_llm_extracted_terms():
    catalog_id = uuid4()
    serum = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Glow Vitamin Serum",
        is_active=True,
    )
    db = _FakeDB([serum])
    out = search_catalog_products(
        db,
        catalog_id,
        "want that glow thing",
        search_terms=["glow", "serum"],
    )
    assert len(out) == 1
    assert out[0]["name"] == "Glow Vitamin Serum"


def test_wants_product_showcase_simple_keywords():
    assert wants_product_showcase("products")
    assert wants_product_showcase("catalog")


def test_wants_product_showcase_negative():
    assert not wants_product_showcase("hello")
    assert not wants_product_showcase("hair serum")


def test_refers_to_recent_product():
    assert refers_to_recent_product("I want this product")
    assert refers_to_recent_product("tell me about that one")
    assert not refers_to_recent_product("I want a blue shirt")


def test_should_search_catalog_this_product_with_context():
    recent = [str(uuid4())]
    assert should_search_catalog("I want this product", recent_product_ids=recent)


def test_format_products_context_for_llm():
    text = _format_products_context_for_llm(
        [{"name": "Serum", "price": 29.99, "currency": "USD", "description": "Brightening serum"}]
    )
    assert "Product catalog" in text
    assert "*Serum*" in text
    assert "29.99 USD" in text


def test_score_product_match_by_name():
    p = Product(id=uuid4(), tenant_id=uuid4(), name="Vitamin C Serum", description="Glow")
    score = _score_product_match(p, [], ["vitamin", "serum"])
    assert score > 0


def test_score_product_match_alpha_first_word_only():
    p = Product(id=uuid4(), tenant_id=uuid4(), name="Hair Color", description="")
    assert _score_product_match(p, [], ["hair", "serum"]) > 0


def test_variant_combo_score_red_size_34():
    p = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Comfort Bra",
        color="Red",
        size="34",
        cup_size="C",
    )
    assert _variant_combo_score(p, ["red", "34"]) >= 175


def test_variant_combo_score_does_not_replace_title_match():
    p = Product(id=uuid4(), tenant_id=uuid4(), name="Hair Growth Serum")
    title = _title_match_score(p.name, [], ["hair", "serum"])
    variant = _variant_combo_score(p, ["hair", "serum"])
    assert title > variant


def test_search_catalog_red_34_finds_variant_row():
    catalog_id = uuid4()
    bra_red_34c = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Comfort Bra",
        color="Red",
        size="34",
        cup_size="C",
        is_active=True,
    )
    bra_red_34d = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Comfort Bra",
        color="Red",
        size="34",
        cup_size="D",
        is_active=True,
    )
    bra_nude_36 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Comfort Bra",
        color="Nude",
        size="36",
        cup_size="D",
        is_active=True,
    )
    db = _FakeDB([bra_red_34c, bra_red_34d, bra_nude_36])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["bra"],
        variant_size="34",
        variant_cup_size="C",
        variant_color="Red",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "red bra 34 C",
        search_terms=["bra"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert out[0]["color"] == "Red"
    assert out[0]["size"] == "34"
    assert out[0]["cup_size"] == "C"


def test_search_catalog_strict_variant_missing_cup_returns_empty():
    catalog_id = uuid4()
    bra_34d = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Comfort Bra",
        size="34",
        cup_size="D",
        is_active=True,
    )
    db = _FakeDB([bra_34d])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["bra"],
        variant_size="34",
        variant_cup_size="C",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "bra 34 C",
        search_terms=["bra"],
        analysis=analysis,
    )
    assert out == []


def test_score_product_match_uses_description():
    p = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        name="Luxury Gift Set",
        description="Includes premium serum and moisturizer",
    )
    score = _score_product_match(p, [], ["serum"])
    assert score > 0


def test_search_catalog_matches_by_product_name():
    catalog_id = uuid4()
    serum = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Vitamin C Serum",
        description="Brightening",
        is_active=True,
    )
    unrelated = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Body Lotion",
        description="Contains serum extracts for dry skin",
        is_active=True,
    )
    db = _FakeDB([serum, unrelated])
    out = search_catalog_products(
        db,
        catalog_id,
        "vitamin serum",
        search_terms=["vitamin", "serum"],
    )
    assert len(out) == 1
    assert out[0]["name"] == "Vitamin C Serum"


def test_search_catalog_named_product_ignores_category_only():
    catalog_id = uuid4()
    bra = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Blossom Style",
        category="Bras",
        is_active=True,
    )
    db = _FakeDB([bra])
    out = search_catalog_products(
        db,
        catalog_id,
        "bras",
        search_terms=["bra"],
    )
    assert out == []


def test_named_product_does_not_keep_first_word_only():
    catalog_id = uuid4()
    foundation = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Maybelline Fit Me Foundation",
        is_active=True,
    )
    lipstick = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Maybelline Superstay Lipstick",
        is_active=True,
    )
    serum = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Hair Serum",
        is_active=True,
    )
    db = _FakeDB([foundation, lipstick, serum])
    out = search_catalog_products(db, catalog_id, "maybelline foundation")
    names = {p["name"] for p in out}
    assert names == {"Maybelline Fit Me Foundation"}


class _FakeProductQuery:
    def __init__(self, products):
        self._products = products
        self._filtered = products

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._products[0] if self._products else None

    def limit(self, n):
        return self

    def order_by(self, *args):
        return self

    def all(self):
        return self._products


class _FakeCatalogQuery:
    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return None


class _FakeDB:
    def __init__(self, products):
        self._products = products
        self.committed = 0

    def commit(self):
        self.committed += 1

    def query(self, model):
        if model.__name__ == "ProductProject":
            return _FakeCatalogQuery()
        if model.__name__ == "Product":
            return _FakeProductQuery(self._products)
        return _FakeProductQuery([])


def test_search_catalog_this_product_uses_recent_ids():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Night Cream",
        price=45,
        currency="USD",
        is_active=True,
    )
    db = _FakeDB([product])
    out = search_catalog_products(
        db,
        catalog_id,
        "I want this product",
        recent_product_ids=[str(product.id)],
        refers_recent_product=True,
    )
    assert len(out) == 1
    assert out[0]["name"] == "Night Cream"


def test_cup_matches_only_the_secondary_size_column():
    assert _cup_matches("B", cup_size="B") is True
    assert _cup_matches("B", cup_size="") is False
    assert _cup_matches("B", cup_size="C") is False


def test_item_variant_matches_title_or_columns():
    item = {
        "name": "Seamless Jacket 36D",
        "description": "",
        "size": "",
        "cup_size": "",
        "color": "",
    }
    assert _item_variant_matches(item, color=None, size="36", cup="D") is True
    assert _item_variant_matches(item, color=None, size="36", cup="C") is False
    item["name"] = "Seamless Jacket"
    item["size"] = "36"
    item["cup_size"] = "D"
    assert _item_variant_matches(item, color=None, size="36", cup="D") is True
    gold = {
        "name": "Gold EDP 90ML",
        "size": "",
        "cup_size": "",
        "color": "",
    }
    assert _item_variant_matches(gold, color=None, size=None, cup="D") is False


def test_apply_audience_hints_adds_male_excludes_for_women():
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["perfume"],
        exclude_title_terms=[],
    )
    _apply_audience_hints("perfume for her", analysis)
    assert "male" in analysis.exclude_title_terms
    assert "for him" in analysis.exclude_title_terms


def test_should_use_semantic_search_for_intent_phrases():
    # Named product types come from the catalog vocabulary, not a fixed list.
    vocab = {"perfume", "bra", "lipstick"}
    intent_analysis = QueryAnalysis(search_catalog=True, query_style="problem", search_mode="beta")
    assert _should_use_semantic_search(
        intent_analysis, "something nice for girlfriend", catalog_vocab=vocab,
    ) is True
    name_analysis = QueryAnalysis(search_catalog=True, query_style="product_name", search_mode="alpha")
    assert _should_use_semantic_search(name_analysis, "blossom bra") is False
    assert _should_use_semantic_search(
        QueryAnalysis(search_catalog=True, query_style="product_name", search_mode="alpha"),
        "perfume for her",
        catalog_vocab=vocab,
    ) is False
    assert _should_use_semantic_search(
        QueryAnalysis(search_catalog=True, query_style="browse", search_mode="alpha", product_search_terms=["nursing", "bra"]),
        "nursing bra",
    ) is False


def test_search_catalog_matches_secondary_size_from_columns():
    catalog_id = uuid4()
    item = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Comfort Fit 32B",
        description="Soft cotton",
        size="32",
        cup_size="B",
        is_active=True,
    )
    db = _FakeDB([item])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["comfort"],
        variant_size="32",
        variant_cup_size="B",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "comfort 32 B",
        search_terms=["comfort"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert out[0]["size"] == "32"
    assert out[0]["cup_size"] == "B"


def test_search_catalog_matches_description_when_title_lacks_the_words():
    catalog_id = uuid4()
    chair = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="ErgoSeat Pro",
        description="office gift, desk chair",
        is_active=True,
    )
    lamp = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Night Lamp",
        is_active=True,
    )
    db = _FakeDB([chair, lamp])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["office", "gift"],
        query_style="problem",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "something for the office as a gift",
        search_terms=["office", "gift"],
        analysis=analysis,
    )
    assert len(out) >= 1
    assert out[0]["name"] == "ErgoSeat Pro"


def test_title_match_outranks_description_match():
    titled = Product(id=uuid4(), tenant_id=uuid4(), name="Running Shoes", description="")
    tagged = Product(id=uuid4(), tenant_id=uuid4(), name="Trail Pack", description="running shoes")
    title_score = _score_product_match(titled, [], ["running", "shoes"])
    tag_score = _score_product_match(tagged, [], ["running", "shoes"])
    assert title_score > tag_score
    assert tag_score > 0


def test_meta_keywords_match_scores_between_size_and_description():
    item = {
        "name": "Healthy Bright Lotion",
        "brand": "Vaseline",
        "size": "100ml",
        "meta_keywords": "brightening, uv protection, dry skin",
        "description": "A daily body lotion for moisturized skin.",
    }
    meta_score = _score_cache_item(item, phrases=[], words=["brightening"], exclude_terms=[])
    desc_score = _score_cache_item(
        {"name": "Other Lotion", "description": "brightening formula"},
        phrases=[],
        words=["brightening"],
        exclude_terms=[],
    )
    title_miss = _score_cache_item(
        {"name": "Plain Lotion", "meta_keywords": "brightening"},
        phrases=[],
        words=["brightening"],
        exclude_terms=[],
    )
    assert meta_score > 0
    assert title_miss > 0
    assert meta_score > desc_score
