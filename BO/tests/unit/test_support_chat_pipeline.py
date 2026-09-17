"""End-to-end pipeline tests: cache search, rotation, guardrails, deterministic recall."""
from uuid import uuid4

import pytest

from app.models.product import Product
from app.services.catalog_cache_service import (
    CatalogCacheData,
    CacheProductRow,
    LARGE_CATEGORY_THRESHOLD,
    collect_candidate_indices,
)
from app.services.chat_shopping_context import ShoppingContext, rotation_exclude_ids
from app.services.support_chat_service import (
    QueryAnalysis,
    ReplyVerification,
    _apply_verification_guardrails,
    _catalog_category_phrase,
    _category_search_tier,
    _clarifying_reply,
    _heuristic_variant_from_message,
    _item_excluded_by_title_terms,
    _filter_products_by_intent,
    _reply_lists_product_card_facts,
    _word_in_title,
    search_catalog_products,
)


class _FakeProductQuery:
    def __init__(self, products):
        self._products = products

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

    def query(self, model):
        if model.__name__ == "ProductProject":
            return _FakeCatalogQuery()
        if model.__name__ == "Product":
            return _FakeProductQuery(self._products)
        return _FakeProductQuery([])


def test_perfume_for_her_excludes_body_wash_and_men():
    catalog_id = uuid4()
    body_wash = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Lux Clear Glow Body Wash 5X Energizing Grapefruit Fragrance 450ml",
        is_active=True,
    )
    men = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="CHANEL BLEU MAN EDP 150ML",
        is_active=True,
    )
    perfume = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="YSL Libre Flowers EDP Florale 90ML",
        is_active=True,
    )
    db = _FakeDB([body_wash, men, perfume])
    analysis = QueryAnalysis(
        search_catalog=True,
        beta_search_terms=["edp", "perfume"],
        beta_match_mode="any",
        search_intent="women's perfume; not body wash or men's",
        exclude_title_terms=["men", "man", "body", "wash"],
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume for her",
        search_terms=["edp", "perfume"],
        analysis=analysis,
    )
    assert len(out) >= 1
    names = " ".join(p["name"] for p in out).upper()
    assert "YSL" in names
    assert "BODY WASH" not in names
    assert "MAN EDP" not in names


def test_same_query_twice_returns_same_skus():
    catalog_id = uuid4()
    products = [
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
            name="Vitamin C Serum",
            is_active=True,
        ),
    ]
    db = _FakeDB(products)
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["hair", "serum"],
    )
    first = search_catalog_products(
        db,
        catalog_id,
        "hair serum",
        search_terms=["hair", "serum"],
        analysis=analysis,
    )
    second = search_catalog_products(
        db,
        catalog_id,
        "hair serum",
        search_terms=["hair", "serum"],
        analysis=analysis,
    )
    assert [p["id"] for p in first] == [p["id"] for p in second]


def test_rotation_excludes_recent_product_ids_from_search():
    catalog_id = uuid4()
    p1 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Alpha Perfume EDP",
        is_active=True,
    )
    p2 = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Beta Perfume EDP",
        is_active=True,
    )
    db = _FakeDB([p1, p2])
    analysis = QueryAnalysis(
        search_catalog=True,
        beta_search_terms=["edp", "perfume"],
        beta_match_mode="any",
    )
    exclude = {str(p1.id)}
    out = search_catalog_products(
        db,
        catalog_id,
        "perfume edp",
        search_terms=["edp", "perfume"],
        analysis=analysis,
        rotation_exclude=exclude,
    )
    ids = {p["id"] for p in out}
    assert str(p1.id) not in ids
    assert str(p2.id) in ids


def test_refers_recent_product_uses_recent_ids():
    catalog_id = uuid4()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Night Cream",
        is_active=True,
    )
    db = _FakeDB([product])
    out = search_catalog_products(
        db,
        catalog_id,
        "I want that one",
        recent_product_ids=[str(product.id)],
        refers_recent_product=True,
    )
    assert len(out) == 1
    assert out[0]["name"] == "Night Cream"


def test_red_lipstick_finds_title_color_match():
    catalog_id = uuid4()
    red_lip = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Matt Moist Long-Lasting Lipstick - Chili Red",
        is_active=True,
    )
    other = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Nude Lip Gloss",
        is_active=True,
    )
    db = _FakeDB([red_lip, other])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["lipstick"],
        variant_color="Red",
    )
    out = search_catalog_products(
        db,
        catalog_id,
        "red lipstick",
        search_terms=["lipstick"],
        analysis=analysis,
    )
    assert len(out) == 1
    assert "Lipstick" in out[0]["name"]


def test_is_smalltalk_detects_thanks_and_ok():
    from app.services.support_chat_service import is_smalltalk

    assert is_smalltalk("thanks") is True
    assert is_smalltalk("thank you!") is True
    assert is_smalltalk("ok") is True
    assert is_smalltalk("blossom bra") is False


def test_guardrails_use_card_intro_when_cards_attached():
    products = [{"id": "1", "name": "CHANEL COCO MADMOISELLE LADY EDP 100ML", "price": 65000}]
    draft = "Great choice! Here are some lovely options for you."
    verification = ReplyVerification(
        approved=True,
        final_reply=draft,
        include_product_cards=True,
    )
    out = _apply_verification_guardrails(
        verification,
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True),
    )
    assert out.include_product_cards is True
    assert "CHANEL" not in out.final_reply
    assert "65000" not in out.final_reply


def test_guardrails_replace_not_found_text_when_cards_attached():
    # Fault A: reply text must not claim "couldn't find" while cards are shown.
    products = [{"id": "1", "name": "IFG Blossom 001 Lace Bra", "price": 1500}]
    draft = "I couldn't find the specific IFG Blossom 001 lace bra, but here are options!"
    verification = ReplyVerification(
        approved=True,
        final_reply=draft,
        include_product_cards=True,
    )
    out = _apply_verification_guardrails(
        verification,
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True),
    )
    assert out.include_product_cards is True
    assert "couldn't find" not in out.final_reply.lower()


def test_guardrails_drop_cards_when_exclude_terms_violated():
    products = [
        {"id": "1", "name": "Men's Cologne EDP", "category": "Fragrance"},
    ]
    verification = ReplyVerification(
        approved=True,
        final_reply="Here you go!",
        include_product_cards=True,
    )
    analysis = QueryAnalysis(
        search_catalog=True,
        search_intent="women's perfume",
        exclude_title_terms=["men"],
    )
    out = _apply_verification_guardrails(
        verification,
        draft="Here you go!",
        matched_products=products,
        analysis=analysis,
    )
    assert out.include_product_cards is False
    assert _filter_products_by_intent(products, analysis) == []


def test_guardrails_keep_allowed_products_when_one_is_excluded():
    products = [
        {"id": "1", "name": "Men's Cologne EDP", "category": "Fragrance"},
        {"id": "2", "name": "Rose Eau de Parfum for Women", "category": "Fragrance"},
    ]
    analysis = QueryAnalysis(
        search_catalog=True,
        search_intent="women's perfume",
        exclude_title_terms=["men"],
    )
    kept = _filter_products_by_intent(products, analysis)
    assert [p["id"] for p in kept] == ["2"]

    out = _apply_verification_guardrails(
        ReplyVerification(
            approved=True,
            final_reply="Here you go!",
            include_product_cards=True,
        ),
        draft="Here you go!",
        matched_products=products,
        analysis=analysis,
    )
    assert out.include_product_cards is True


def test_guardrails_keep_cards_when_draft_claims_nothing_found():
    products = [{"id": "1", "name": "Silk Nighty Black", "price": 2400}]
    draft = "Sorry, I couldn't find anything like that."
    out = _apply_verification_guardrails(
        ReplyVerification(approved=True, final_reply=draft, include_product_cards=False),
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True),
    )
    assert out.include_product_cards is True
    assert "couldn't find" not in out.final_reply.lower()


def test_guardrails_allow_partial_match_wording_with_cards():
    products = [{"id": "1", "name": "Cotton Nighty Pink", "price": 1800}]
    draft = "We don't have that exact shade, but these are close."
    out = _apply_verification_guardrails(
        ReplyVerification(approved=True, final_reply=draft, include_product_cards=True),
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True),
    )
    assert out.include_product_cards is True
    assert out.final_reply == draft


def test_guardrails_keep_clean_llm_intro_when_cards_attached():
    products = [{"id": "1", "name": "Matte Lipstick Ruby", "price": 1200}]
    draft = "Nice pick, these shades are popular with our customers right now."
    out = _apply_verification_guardrails(
        ReplyVerification(approved=True, final_reply=draft, include_product_cards=True),
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True),
    )
    assert out.final_reply == draft
    assert out.include_product_cards is True


def test_guardrails_keep_long_draft_when_cards_attached():
    """Length alone is not a reason to throw away an answer that has cards."""
    products = [{"id": "1", "name": "Matte Lipstick Ruby", "price": 1200}]
    draft = (
        "These shades are all long-wear and transfer resistant, so they hold up "
        "through a full day. The ruby tone reads warm in daylight and deeper "
        "indoors, and it layers well over a lip balm if you want a softer finish. "
        "Tap any card below to see the full details and pick your shade."
    )
    out = _apply_verification_guardrails(
        ReplyVerification(approved=True, final_reply=draft, include_product_cards=True),
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True),
    )
    assert out.final_reply == draft
    assert out.include_product_cards is True


def test_guardrails_keep_kb_answer_alongside_cards():
    products = [{"id": "1", "name": "Matte Lipstick Ruby", "price": 1200}]
    draft = (
        "Returns are accepted within 7 days of delivery as long as the seal is intact. "
        "Here are the shades we have in that range for you to look through."
    )
    out = _apply_verification_guardrails(
        ReplyVerification(approved=True, final_reply=draft, include_product_cards=True),
        draft=draft,
        matched_products=products,
        analysis=QueryAnalysis(search_catalog=True, search_docs=True),
        kb_context="Our return policy allows returns within 7 days of delivery.",
    )
    assert out.final_reply == draft
    assert out.include_product_cards is True


def test_category_tier_matches_multi_word_query():
    assert _category_search_tier("Makeup", ["makeup"]) > 0
    assert _category_search_tier("Makeup", ["makeup", "women"]) > 0
    assert _category_search_tier("Makeup", ["shoes", "laptop"]) == 0


def test_word_in_title_matches_plural_and_hyphen_variants():
    assert _word_in_title("shoes", "Running Shoe Blue") is True
    assert _word_in_title("makeup", "Matte Make-Up Kit") is True
    assert _word_in_title("bra", "Braun Trimmer") is False


def test_heuristic_does_not_parse_digit_letter_as_size():
    _, size, cup = _heuristic_variant_from_message("do you have size 42")
    assert cup == ""
    assert size != "42"
    _, size_on, cup_on = _heuristic_variant_from_message("do you have 34c")
    assert (size_on, cup_on) == ("34", "C")
    _, size_bra, cup_bra = _heuristic_variant_from_message("bra 36 d")
    assert (size_bra, cup_bra) == ("36", "D")


def test_clarifying_reply_asks_for_name_without_dumping_categories():
    text = _clarifying_reply(["Makeup", "Hair Care", "Uncategorized"], opener="Happy to help!")
    assert "Happy to help!" in text
    assert "Makeup" not in text and "Hair Care" not in text
    assert "catalog" not in text.lower() and "knowledge base" not in text.lower()
    assert "product name" in text.lower() or "brand" in text.lower()


def test_catalog_category_phrase_formats_list():
    assert _catalog_category_phrase(["Makeup"]) == "Makeup"
    assert _catalog_category_phrase(["Makeup", "Hair"]) == "Makeup and Hair"
    assert _catalog_category_phrase([]) == ""


def test_catalog_category_phrase_leads_with_relevant_categories():
    """A hairspray question should not be answered with "we have baby oil"."""
    categories = ["After Shave", "Baby Oil", "BB Creams", "Hair Care", "Blush"]
    phrase = _catalog_category_phrase(categories, limit=2, query="loreal hairspray")
    assert phrase.startswith("Hair Care")


def test_long_vision_caption_searches_on_analyzed_terms():
    """A caption's filler words must not replace the terms analyze picked out."""
    from app.services.support_chat_service import (
        _message_is_descriptive_text,
        _resolve_search_words,
        _score_cache_item,
    )

    caption = (
        "L'Oreal Elnett Satin Hairspray, extra hold, gold canister with purple "
        "accents, offers 20% extra free. Suitable for all hair types."
    )
    assert _message_is_descriptive_text(caption) is True
    assert _message_is_descriptive_text("red satin nighty size L") is False

    analysis = QueryAnalysis(
        search_catalog=True,
        query_style="product_name",
        product_search_terms=["loreal", "elnett", "hairspray"],
    )
    phrases, words = _resolve_search_words(
        caption, analysis, color=None, size=None, cup=None,
    )
    assert words == ["loreal", "elnett", "hairspray"]

    unrelated = {
        "id": "2",
        "name": "Baby Oil 100ml",
        "description": "gold cap, suitable for all skin types",
    }
    assert _score_cache_item(unrelated, phrases=phrases, words=words, exclude_terms=[]) == -1


def test_descriptive_caption_does_not_lock_packaging_variants():
    """"gold canister" and "medium size" in a vision caption are not product filters."""
    from app.services.support_chat_service import _apply_shopping_fallback

    caption = (
        "L'Oreal Elnett Satin Hairspray, extra hold, gold canister with purple "
        "accents, offers 20% extra free. Suitable for all hair types."
    )
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["loreal", "elnett", "hairspray"],
    )
    out = _apply_shopping_fallback(caption, analysis, catalog_enabled=True)
    assert out.variant_color == ""
    assert out.variant_size == ""
    assert "canister" not in (out.product_search_terms or [])
    assert "hairspray" in (out.product_search_terms or [])


def test_reply_lists_product_card_facts_detects_price_in_text():
    products = [{"id": "1", "name": "Sample Product", "price": 9950}]
    assert _reply_lists_product_card_facts("Great deal at 9950 USD!", products) is True
    assert _reply_lists_product_card_facts("Tap below for details.", products) is False


def _large_perfume_cache():
    items = []
    by_category = {"perfume": []}
    for i in range(LARGE_CATEGORY_THRESHOLD + 50):
        row = CacheProductRow(
            id=str(i),
            name=f"Brand Perfume EDP {i}",
            category="Perfume",
            tokens=["perfume", "edp", "brand"],
        )
        idx = len(items)
        items.append(row)
        by_category["perfume"].append(idx)
    by_token = {"perfume": list(range(len(items))), "edp": list(range(len(items)))}
    return CatalogCacheData(
        product_project_id="cat-1",
        categories=["Perfume"],
        items=items,
        by_category=by_category,
        by_token=by_token,
    )


def test_large_category_bucket_respects_the_requested_cap():
    indices = collect_candidate_indices(
        _large_perfume_cache(),
        category_filter="perfume",
        search_tokens=["edp"],
        max_candidates=200,
    )

    # Every row matched the query, so the caller's window is what bounds this.
    assert len(indices) == 200


def test_large_category_bucket_falls_back_to_a_small_blind_sample():
    indices = collect_candidate_indices(
        _large_perfume_cache(),
        category_filter="perfume",
        search_tokens=["telescope"],
        max_candidates=200,
    )

    assert len(indices) == 150


def test_rotation_window_five_messages():
    ctx = ShoppingContext(customer_message_count=7)
    ctx.shown_product_ids = [
        {"id": "a", "at_customer_message_index": 1},
        {"id": "b", "at_customer_message_index": 5},
        {"id": "c", "at_customer_message_index": 6},
    ]
    excluded = rotation_exclude_ids(ctx)
    assert "a" not in excluded
    assert "b" in excluded
    assert "c" in excluded


def test_item_excluded_by_title_terms():
    item = {"name": "Men's Sport EDP", "category": "Fragrance"}
    assert _item_excluded_by_title_terms(item, ["men"]) is True


def test_kb_fail_closed_strips_invented_policy():
    from app.services.support_chat_service import (
        _KB_EMPTY_POLICY_REPLY,
        _strip_invented_policy_from_reply,
    )

    invented = "We offer a 30-day return policy with full refund."
    assert _strip_invented_policy_from_reply(invented) == _KB_EMPTY_POLICY_REPLY
    assert _strip_invented_policy_from_reply("Contact us anytime.") == "Contact us anytime."


def test_guardrails_block_policy_when_kb_empty():
    verification = ReplyVerification(
        approved=True,
        final_reply="You can return within 30 days for a full refund.",
        include_product_cards=False,
    )
    out = _apply_verification_guardrails(
        verification,
        draft=verification.final_reply,
        matched_products=[],
        analysis=QueryAnalysis(search_docs=True),
        kb_context="",
    )
    assert "30" not in out.final_reply
    assert "refund" not in out.final_reply.lower()


def test_search_result_limit_is_stable_across_queries():
    """Paging rotates the result set, so every shop turn returns one card page."""
    from app.services.support_chat_service import (
        _DEFAULT_RESULT_LIMIT,
        _search_result_limit,
    )

    analysis = QueryAnalysis(search_catalog=True)
    assert _search_result_limit(analysis, "show more options") == _DEFAULT_RESULT_LIMIT
    assert _search_result_limit(analysis, "red lipstick") == _DEFAULT_RESULT_LIMIT


def test_expand_exclude_title_terms_includes_synonyms():
    from app.services.support_chat_service import _expand_exclude_title_terms

    expanded = _expand_exclude_title_terms(["men"])
    assert "man" in expanded
    assert "mens" in expanded


def test_shopping_fallback_enables_catalog_search():
    from app.services.support_chat_service import _apply_shopping_fallback

    analysis = QueryAnalysis(search_catalog=False, search_docs=False)
    out = _apply_shopping_fallback("red lipstick", analysis, catalog_enabled=True)
    assert out.search_catalog is True
    assert "lipstick" in out.product_search_terms or "red" in out.product_search_terms


def test_shopping_fallback_clears_kb_on_product_query():
    from app.services.support_chat_service import _apply_shopping_fallback

    analysis = QueryAnalysis(
        search_catalog=True,
        search_docs=True,
        docs_query="red lipstick",
    )
    out = _apply_shopping_fallback("do you have red lipstick", analysis, catalog_enabled=True)
    assert out.search_catalog is True
    assert out.search_docs is False
    assert out.docs_query == ""


def test_shopping_fallback_keeps_kb_for_policy_only():
    from app.services.support_chat_service import _apply_shopping_fallback

    analysis = QueryAnalysis(search_catalog=True, search_docs=False)
    out = _apply_shopping_fallback("what is your return policy", analysis, catalog_enabled=True)
    assert out.search_catalog is False
    assert out.search_docs is True


def test_shopping_fallback_mixed_product_and_policy():
    from app.services.support_chat_service import _apply_shopping_fallback

    analysis = QueryAnalysis(search_catalog=False, search_docs=False)
    out = _apply_shopping_fallback(
        "do you have serum and what is the return policy",
        analysis,
        catalog_enabled=True,
    )
    assert out.search_catalog is True
    assert out.search_docs is True


def test_how_long_product_question_is_not_policy_only():
    from app.services.support_chat_service import _is_policy_only_request

    assert _is_policy_only_request("how long does this lipstick last") is False
    assert _is_policy_only_request("what is your return policy") is True


def test_smalltalk_nudge_after_shopping_ack():
    from app.services.chat_shopping_context import ShoppingContext
    from app.services.support_chat_service import (
        _smalltalk_follow_up_hint,
        _smalltalk_should_nudge,
    )

    assert _smalltalk_should_nudge("ok") is True
    assert _smalltalk_should_nudge("bye") is False
    ctx = ShoppingContext(
        last_reply_mode="shop",
        last_search={"search_intent": "women's perfume"},
    )
    hint = _smalltalk_follow_up_hint(ctx)
    assert "follow-up" in hint.lower()
    assert "perfume" in hint.lower()


def test_analyze_llm_runs_for_catalog_projects_and_skips_without_catalog():
    """Every shopping turn goes through analyze; only catalog-less projects skip it."""
    from app.services.support_chat_service import _can_skip_analyze_llm

    vocab = {"lipstick", "serum", "widget"}
    for message in ("red lipstick", "gift for my wife", "show more"):
        assert _can_skip_analyze_llm(
            message, catalog_enabled=True, catalog_vocab=vocab,
        ) is False
    assert _can_skip_analyze_llm(
        "what is your return policy", catalog_enabled=True, catalog_vocab=vocab,
    ) is False
    assert _can_skip_analyze_llm(
        "red lipstick", catalog_enabled=False, catalog_vocab=vocab,
    ) is True


def test_fast_shopping_analysis_sets_catalog_only():
    from app.services.support_chat_service import _fast_shopping_analysis

    out = _fast_shopping_analysis("red lipstick")
    assert out.search_catalog is True
    assert out.search_docs is False
    assert out.query_style == "product_name"
    assert "lipstick" in out.product_search_terms or "red" in out.product_search_terms


def test_whatsapp_image_starts_on_alpha():
    """Image catalog search uses Alpha→Beta→Gemma; typed chat keeps its mode."""
    from app.services.catalog_search_router import (
        SEARCH_MODE_ALPHA,
        SEARCH_MODE_GEMMA,
        classify_search_mode,
    )
    from app.services.support_chat_service import (
        _image_search_query_attempts,
        _whatsapp_image_search_mode,
    )

    assert classify_search_mode("elnett hairspray") == SEARCH_MODE_ALPHA
    assert classify_search_mode("white bra") == SEARCH_MODE_GEMMA

    assert (
        _whatsapp_image_search_mode(
            SEARCH_MODE_GEMMA,
            inbound_media_type="image",
            image_catalog_search=True,
        )
        == SEARCH_MODE_ALPHA
    )
    assert (
        _whatsapp_image_search_mode(
            SEARCH_MODE_ALPHA,
            inbound_media_type="audio",
            image_catalog_search=True,
        )
        == SEARCH_MODE_ALPHA
    )
    attempts = _image_search_query_attempts(
        "sports bra",
        product_type_vocab={"bra", "sports"},
        priority_tokens=["bra"],
    )
    assert attempts[0] == "sports bra"
    assert "bra" in attempts
    assert attempts.index("bra") < attempts.index("sports")


def test_image_catalog_search_fallback_single_word():
    from unittest.mock import patch

    from app.services.support_chat_service import (
        QueryAnalysis,
        _search_catalog_image_with_fallback,
    )

    catalog_id = uuid4()
    bra = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="White Sports Bra",
        is_active=True,
    )
    cream = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_project_id=catalog_id,
        name="Whitening Hand Cream",
        is_active=True,
    )
    db = _FakeDB([bra, cream])
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["sports", "bra"],
        beta_search_terms=["sports", "bra"],
        search_mode="alpha",
    )
    with patch(
        "app.services.support_chat_service._extract_brands_from_message",
        return_value=[],
    ):
        products, used_analysis, query = _search_catalog_image_with_fallback(
            db,
            catalog_id,
            "sports bra",
            limit=5,
            channel=None,
            recent_product_ids=None,
            refers_recent_product=False,
            analysis=analysis,
            client=None,
            rotation_exclude=None,
            strict_rotation=False,
        )
    assert products
    assert "Bra" in products[0]["name"]
    assert query in {"sports bra", "sports", "bra"}
    assert used_analysis.search_mode in {"alpha", "beta", "gemma"}


def test_image_catalog_search_runs_alpha_beta_gemma_per_query():
    from unittest.mock import patch

    from app.services.catalog_search_router import (
        SEARCH_MODE_ALPHA,
        SEARCH_MODE_BETA,
        SEARCH_MODE_GEMMA,
    )
    from app.services.support_chat_service import (
        QueryAnalysis,
        _image_query_has_variant_signals,
        _search_catalog_image_with_fallback,
    )

    catalog_id = uuid4()
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["red", "nighty"],
        beta_search_terms=["red", "nighty"],
        variant_color="red",
        search_mode="alpha",
    )
    assert _image_query_has_variant_signals("red nighty", analysis)

    modes_tried: list[str] = []

    def _fake_search(_db, _cid, _msg, **kwargs):
        mode = (kwargs.get("analysis") or analysis).search_mode
        modes_tried.append(mode)
        if mode == SEARCH_MODE_GEMMA:
            return [{"name": "Red Satin Nighty", "id": str(uuid4())}]
        return []

    db = _FakeDB([])
    with patch(
        "app.services.support_chat_service.search_catalog_products",
        side_effect=_fake_search,
    ), patch(
        "app.services.support_chat_service._extract_brands_from_message",
        return_value=[],
    ):
        products, _, query = _search_catalog_image_with_fallback(
            db,
            catalog_id,
            "red nighty",
            limit=5,
            channel=None,
            recent_product_ids=None,
            refers_recent_product=False,
            analysis=analysis,
            client=None,
            rotation_exclude=None,
            strict_rotation=False,
        )
    assert products
    assert modes_tried[:3] == [
        SEARCH_MODE_ALPHA,
        SEARCH_MODE_BETA,
        SEARCH_MODE_GEMMA,
    ]
    assert query == "red nighty"


def test_validate_image_hits_requires_all_query_words_in_title():
    from app.services.support_chat_service import (
        _product_matches_image_search_query,
        _validate_image_hits_by_query_words,
    )

    apple_banana = {"name": "Fresh Apple Banana Smoothie Mix", "id": "1"}
    apple_only = {"name": "Green Apple Juice", "id": "2"}
    banana_only = {"name": "Organic Banana Chips", "id": "3"}

    assert _product_matches_image_search_query(apple_banana, "apple banana")
    assert not _product_matches_image_search_query(apple_only, "apple banana")
    assert _validate_image_hits_by_query_words(
        [apple_banana, apple_only, banana_only],
        "apple banana",
    ) == [apple_banana]
    assert _validate_image_hits_by_query_words([apple_only], "apple") == [apple_only]


def test_reject_hits_without_type_anchor_blocks_satin_makeup():
    from app.services.support_chat_service import (
        QueryAnalysis,
        _reject_hits_without_type_anchor,
    )

    analysis = QueryAnalysis(
        search_catalog=True,
        search_intent="women's satin nighty or nightgown",
        product_search_terms=["satin"],
        query_style="product_name",
    )
    vocab = {"satin", "nighty", "nightgown", "lipstick", "foundation"}
    type_vocab = {"nighty", "nightgown", "lipstick", "foundation"}
    hits = [
        {"name": "Rimmel London Stay Satin Liquid Lip Colour", "category": "Makeup"},
        {"name": "Eveline Satin Matt Foundation", "category": "Makeup"},
    ]
    filtered = _reject_hits_without_type_anchor(
        hits,
        "satin",
        analysis,
        catalog_vocab=vocab,
        distilled_query="nighty",
        product_type_vocab=type_vocab,
    )
    assert filtered == []


def test_image_search_runs_all_modes_and_validates_query_words():
    from unittest.mock import patch

    from app.services.catalog_search_router import (
        SEARCH_MODE_ALPHA,
        SEARCH_MODE_BETA,
        SEARCH_MODE_GEMMA,
    )
    from app.services.support_chat_service import (
        QueryAnalysis,
        _search_catalog_image_with_fallback,
        _validate_image_hits_by_query_words,
    )

    perfume = {"name": "Montblanc Eau de Toilette – Elegant", "id": "p1"}
    nighty = {"name": "Bridal Wear Long Nighty - 2918", "id": "n1"}
    assert _validate_image_hits_by_query_words([perfume, nighty], "nighty") == [nighty]
    assert _validate_image_hits_by_query_words([perfume, nighty], "elegant nighty") == []

    catalog_id = uuid4()
    analysis = QueryAnalysis(
        search_catalog=True,
        product_search_terms=["nighty"],
        beta_search_terms=["nighty"],
        search_mode="alpha",
    )
    modes_tried: list[str] = []

    def _fake_search(_db, _cid, msg, **kwargs):
        mode = (kwargs.get("analysis") or analysis).search_mode
        modes_tried.append((mode, msg))
        if msg == "nighty" and mode == SEARCH_MODE_ALPHA:
            return [nighty, perfume]
        return []

    db = _FakeDB([])
    with patch(
        "app.services.support_chat_service.search_catalog_products",
        side_effect=_fake_search,
    ), patch(
        "app.services.support_chat_service._extract_brands_from_message",
        return_value=[],
    ), patch(
        "app.services.support_chat_service._catalog_product_type_vocabulary",
        return_value={"nighty", "nightgown", "elegant"},
    ):
        products, _, query = _search_catalog_image_with_fallback(
            db,
            catalog_id,
            "elegant nighty",
            limit=5,
            channel=None,
            recent_product_ids=None,
            refers_recent_product=False,
            analysis=analysis,
            client=None,
            rotation_exclude=None,
            strict_rotation=False,
            distilled_query="nighty",
        )
    assert products
    assert products[0]["name"] == nighty["name"]
    assert query == "nighty"
    assert SEARCH_MODE_ALPHA in [m for m, _ in modes_tried]
    assert SEARCH_MODE_BETA in [m for m, _ in modes_tried]
    assert SEARCH_MODE_GEMMA in [m for m, _ in modes_tried]


def test_reject_hits_without_type_anchor_filters_mixed_perfume_rows():
    from app.services.support_chat_service import (
        QueryAnalysis,
        _reject_hits_without_type_anchor,
    )

    analysis = QueryAnalysis(
        search_catalog=True,
        search_intent="women's elegant nighty for personal use",
        product_search_terms=["elegant", "women", "womens"],
        query_style="product_name",
    )
    vocab = {"elegant", "women", "womens", "nighty", "parfum", "toilette"}
    type_vocab = {"nighty", "nightgown", "parfum", "toilette", "elegant"}
    hits = [
        {"name": "Montblanc Femme Individuelle Eau de Toilette – Elegant", "category": "Perfume"},
        {"name": "Bridal Wear Long Nighty - 2918", "category": "Lingerie"},
    ]
    filtered = _reject_hits_without_type_anchor(
        hits,
        "elegant women's",
        analysis,
        catalog_vocab=vocab,
        distilled_query="nighty",
        product_type_vocab=type_vocab,
    )
    assert len(filtered) == 1
    assert "Nighty" in filtered[0]["name"]
