"""Tests for chat follow-up detection and replies."""
from app.services.chat_followup_service import (
    build_follow_up_reply,
    build_order_reply,
    classify_follow_up,
    detect_language_preference,
    parse_size_hint,
    select_ordered_product,
)


def test_classify_price_follow_up():
    assert classify_follow_up("Price") == "price"
    assert classify_follow_up("kitne") == "price"


def test_classify_photo_follow_up():
    assert classify_follow_up("Pic") == "photo"
    assert classify_follow_up("Photo bhejo") == "photo"


def test_classify_size_follow_up():
    assert classify_follow_up("36") == "size"
    assert classify_follow_up("size 36") == "size"


def test_a_described_size_is_a_search_not_a_follow_up():
    """"cotton 36" names a product; the follow-up path can only re-show the last ones."""
    assert classify_follow_up("Cotton 36") is None


def test_detect_urdu_preference():
    assert detect_language_preference("Please Urdu") == "ur_roman"
    assert detect_language_preference("urdu mein") == "ur_roman"


def test_build_price_reply_with_products():
    products = [{"name": "Test Bra", "price": 999, "currency": "PKR"}]
    result = build_follow_up_reply("price", products, preferred_language="urdu")
    assert "price" in result.text.lower() or "999" in result.text
    assert len(result.products) == 1


def test_classify_order_follow_up():
    assert classify_follow_up("I want this") == "order"
    assert classify_follow_up("buy") == "order"
    assert classify_follow_up("order it please") == "order"
    assert classify_follow_up("ye chahiye") == "order"
    assert classify_follow_up("mujhe yeh lena hai") == "order"


def test_shopping_message_is_not_an_order():
    """An order word plus a product name is still a search."""
    assert classify_follow_up("I want a black nighty") is None
    assert classify_follow_up("do you have cotton nighties") is None


def test_order_status_question_is_not_an_order():
    """"where is my order" is a support question, not a checkout request."""
    assert classify_follow_up("where is my order") is None
    assert classify_follow_up("I want to cancel my order") is None


def test_variant_narrowing_is_not_an_order():
    """"this in red" is the customer still choosing, not checking out."""
    assert classify_follow_up("I want this in red") is None


def test_select_ordered_product_by_name():
    products = [
        {"id": "1", "name": "Silk Nighty Black"},
        {"id": "2", "name": "Cotton Nighty Pink"},
    ]
    assert select_ordered_product("I want the pink one", products)["id"] == "2"
    assert select_ordered_product("buy the silk one", products)["id"] == "1"


def test_select_ordered_product_falls_back_to_earlier_choice():
    products = [
        {"id": "1", "name": "Silk Nighty Black"},
        {"id": "2", "name": "Cotton Nighty Pink"},
    ]
    assert select_ordered_product("order it", products) is None
    assert (
        select_ordered_product("order it", products, previously_selected_id="2")["id"]
        == "2"
    )
    assert select_ordered_product("order it", products[:1])["id"] == "1"


def test_build_order_reply_returns_checkout_link():
    product = {
        "id": "1",
        "name": "Silk Nighty Black",
        "checkout_url": "https://shop.example/p/1",
    }
    result = build_order_reply([product], selected=product)
    assert "https://shop.example/p/1" in result.text
    assert [p["id"] for p in result.products] == ["1"]
    assert result.reply_mode == "order"


def test_build_order_reply_asks_which_product_when_ambiguous():
    products = [
        {"id": "1", "name": "Silk Nighty Black"},
        {"id": "2", "name": "Cotton Nighty Pink"},
    ]
    result = build_order_reply(products, selected=None)
    assert "Silk Nighty Black" in result.text
    assert len(result.products) == 2
    assert result.reply_mode == "shop"


def test_build_order_reply_without_link_points_at_the_card():
    product = {"id": "1", "name": "Silk Nighty Black"}
    result = build_order_reply([product], selected=product, preferred_language="urdu")
    assert "Silk Nighty Black" in result.text
    assert result.products == [product]


def test_parse_size_hint():
    assert parse_size_hint("36") == "36"
    assert parse_size_hint("size 36") == "36"
    assert parse_size_hint("Cotton 36") is None
