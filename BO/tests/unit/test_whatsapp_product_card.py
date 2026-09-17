"""WhatsApp product card copy matches embed card fields."""
from app.services.whatsapp_service import WhatsAppService, _is_whatsapp_image_url


def test_product_body_includes_name_price_and_in_stock():
    body = WhatsAppService._product_body_text(
        "L'Oréal Serum",
        "Brightening vitamin C serum for daily use.",
        24.99,
        "USD",
    )
    assert "*L'Oréal Serum*" in body
    assert "Brightening vitamin C serum" in body
    assert "USD 24.99" in body
    assert "In Stock" in body


def test_whatsapp_image_url_requires_https():
    assert _is_whatsapp_image_url("https://cdn.example.com/img.jpg")
    assert not _is_whatsapp_image_url("http://cdn.example.com/img.jpg")
    assert not _is_whatsapp_image_url("https://localhost/img.jpg")
    assert not _is_whatsapp_image_url(None)


def test_product_body_includes_variant_color_size_cup():
    body = WhatsAppService._product_body_text(
        "Comfort Bra",
        "Wireless everyday bra",
        39.99,
        "USD",
        color="Nude",
        size="34",
        cup_size="C",
    )
    assert "Nude | 34 | C" in body


def test_product_body_truncates_long_description():
    long_desc = "Line one about the product. " * 5 + "\nLine two more detail. " * 5
    body = WhatsAppService._product_body_text("Widget", long_desc, 10.0, "PKR")
    assert len(body) <= 1024
    assert "..." in body
    assert "Line one about" in body


def test_product_body_shows_discount_price_like_embed():
    body = WhatsAppService._product_body_text(
        "Sale Serum",
        "Daily serum",
        2000.0,
        "PKR",
        discount_price=1500.0,
    )
    assert "~PKR 2,000.00~ *PKR 1,500.00*" in body


def test_product_body_ignores_invalid_discount():
    body = WhatsAppService._product_body_text(
        "Full Price Item",
        "No sale",
        100.0,
        "USD",
        discount_price=100.0,
    )
    assert "USD 100.00" in body
    assert "~" not in body


def test_extract_inbound_includes_message_id():
    from app.services.whatsapp_inbound_service import extract_inbound_text_messages

    payload = {
        "object": "whatsapp_business_account",
        "entry": [{
            "changes": [{
                "value": {
                    "metadata": {"phone_number_id": "123"},
                    "messages": [{
                        "id": "wamid.abc",
                        "from": "15551234567",
                        "type": "text",
                        "text": {"body": "hello"},
                    }],
                }
            }]
        }],
    }
    out = extract_inbound_text_messages(payload)
    assert len(out) == 1
    assert out[0]["message_id"] == "wamid.abc"
    assert out[0]["body"] == "hello"
