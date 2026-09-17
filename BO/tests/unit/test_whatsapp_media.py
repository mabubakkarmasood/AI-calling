"""Unit tests for WhatsApp Phase A/B media parsing and helpers (no catalog search)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.whatsapp_webhook_parser import extract_inbound_messages, extract_inbound_text_messages
from app.services.whatsapp_media_service import (
    analyze_whatsapp_image,
    audio_transcript_suggests_catalog_search,
    build_whatsapp_audio_search_message,
    build_whatsapp_image_search_message,
    format_whatsapp_media_context,
    media_text_suggests_catalog_search,
    normalize_whatsapp_transcript,
    project_allows_whatsapp_media,
    transcribe_whatsapp_audio,
    vision_image_suggests_catalog_search,
)

_LINGERIE_VOCAB = {"nighty", "nighties", "nightie", "bra", "handbag", "dress"}


def _patch_vocab(vocab=None):
    return patch(
        "app.services.whatsapp_media_service._load_catalog_vocab",
        return_value=vocab if vocab is not None else _LINGERIE_VOCAB,
    )


def _sample_payload(*messages):
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": "12345"},
                            "messages": list(messages),
                        }
                    }
                ]
            }
        ],
    }


def test_extract_inbound_text_message():
    payload = _sample_payload(
        {"from": "923001234567", "id": "w1", "type": "text", "text": {"body": "Hello"}}
    )
    msgs = extract_inbound_messages(payload)
    assert len(msgs) == 1
    assert msgs[0]["media_type"] == "text"
    assert msgs[0]["body"] == "Hello"
    assert msgs[0]["phone_number_id"] == "12345"


def test_extract_inbound_image_with_caption():
    payload = _sample_payload(
        {
            "from": "923001234567",
            "id": "w2",
            "type": "image",
            "image": {"id": "img-99", "caption": "Broken screen"},
        }
    )
    msgs = extract_inbound_messages(payload)
    assert len(msgs) == 1
    assert msgs[0]["media_type"] == "image"
    assert msgs[0]["media_id"] == "img-99"
    assert msgs[0]["body"] == "Broken screen"


def test_extract_inbound_audio():
    payload = _sample_payload(
        {
            "from": "923001234567",
            "id": "w3",
            "type": "audio",
            "audio": {"id": "aud-1"},
        }
    )
    msgs = extract_inbound_messages(payload)
    assert len(msgs) == 1
    assert msgs[0]["media_type"] == "audio"
    assert msgs[0]["media_id"] == "aud-1"


def test_extract_inbound_text_messages_wrapper_filters_media():
    payload = _sample_payload(
        {"from": "923001234567", "id": "w1", "type": "text", "text": {"body": "Hi"}},
        {"from": "923001234567", "id": "w2", "type": "audio", "audio": {"id": "a1"}},
    )
    text_only = extract_inbound_text_messages(payload)
    assert len(text_only) == 1
    assert text_only[0]["body"] == "Hi"


def test_format_whatsapp_media_context_image():
    ctx = format_whatsapp_media_context(media_type="image", vision_summary="Error E42 on display")
    assert "vision summary" in ctx.lower()
    assert "E42" in ctx


def test_format_whatsapp_media_context_image_with_catalog_search():
    ctx = format_whatsapp_media_context(
        media_type="image",
        vision_summary="Red handbag with gold clasp",
        catalog_search_used=True,
    )
    assert "catalog search" in ctx.lower()
    assert "confirm" in ctx.lower()


def test_normalize_whatsapp_transcript_collapses_ellipsis():
    assert normalize_whatsapp_transcript("You self... White... bra") == "You self White bra"


def test_media_text_suggests_catalog_search_uses_catalog_vocab():
    with _patch_vocab({"nighty", "handwash"}):
        assert media_text_suggests_catalog_search("red nighty", catalog_linked=True)
        assert not media_text_suggests_catalog_search("I need a refund", catalog_linked=True)


def test_media_text_suggests_catalog_search_you_sell_pattern():
    assert media_text_suggests_catalog_search(
        "You sell nighties, short nighties or fancy nighties.",
        catalog_linked=True,
        catalog_vocab=set(),
    )


def test_vision_image_suggests_catalog_search_product_photo():
    with _patch_vocab(set()):
        assert vision_image_suggests_catalog_search(
            "",
            "Red leather handbag with gold clasp and brand label visible",
            catalog_linked=True,
        )


def test_vision_image_suggests_catalog_search_caption_shop():
    assert vision_image_suggests_catalog_search(
        "Do you have this in medium?",
        "Black sports bra, Nike logo on tag",
        catalog_linked=True,
        catalog_vocab=_LINGERIE_VOCAB,
    )


def test_vision_image_suggests_catalog_search_defect_no_shop():
    assert not vision_image_suggests_catalog_search(
        "",
        "Cracked phone screen with visible fracture, customer damage photo",
        catalog_linked=True,
    )


def test_vision_image_suggests_catalog_search_no_catalog():
    assert not vision_image_suggests_catalog_search(
        "show me this",
        "Red dress size M",
        catalog_linked=False,
    )


def test_build_whatsapp_image_search_message():
    assert build_whatsapp_image_search_message(
        "Do you have this?",
        "Red handbag, gold clasp",
    ) == "red handbag"
    assert build_whatsapp_image_search_message("", "Red handbag, gold clasp") == (
        "red handbag"
    )


def test_image_search_message_prefers_the_short_vision_query():
    """The catalog gets a grounded short query, not the whole caption."""
    description = (
        "L'Oreal Elnett Satin Hairspray, extra hold, gold canister with purple "
        "accents, offers 20% extra free. Suitable for all hair types."
    )
    vocab = {"loreal", "elnett", "hairspray"}
    brands = ["L'Oreal"]
    assert build_whatsapp_image_search_message(
        "", description, vision_query="elnett hairspray",
    ) == "elnett hairspray"
    assert build_whatsapp_image_search_message(
        "do you have this", description, vision_query="elnett hairspray",
    ) == "elnett hairspray"
    grounded = build_whatsapp_image_search_message(
        "", description, catalog_vocab=vocab, catalog_brands=brands,
    )
    assert "hairspray" in grounded.lower() or "elnett" in grounded.lower()
    assert "suitable" not in grounded.lower()


def test_parse_distilled_product_name_strips_marketing():
    from app.services.whatsapp_media_service import (
        assemble_image_catalog_search_query,
        cap_image_catalog_search_query,
        parse_distilled_product_name,
    )

    vocab = {"elnett", "hairspray", "hand", "cream"}
    brands = ["Eveline", "L'Oreal"]

    assert parse_distilled_product_name(
        '{"terms": ["elnett", "hairspray"]}',
        catalog_vocab=vocab,
    ) == "elnett hairspray"
    assert parse_distilled_product_name(
        '{"brand": "Eveline", "terms": ["hand", "cream"]}',
        catalog_vocab=vocab,
        catalog_brands=brands,
    ) == "Eveline hand cream"
    assert parse_distilled_product_name(
        '{"brand": "UnknownBrand", "terms": ["hand", "cream"]}',
        catalog_vocab=vocab,
        catalog_brands=brands,
    ) == "hand cream"
    assert parse_distilled_product_name(
        '{"brand": "Loreal", "terms": ["elnett", "hairspray"]}',
        catalog_vocab=vocab,
        catalog_brands=brands,
    ) == "elnett hairspray"
    assert parse_distilled_product_name('{"terms": []}') == ""
    long_name = parse_distilled_product_name(
        '{"terms": ["one", "two", "three", "four", "five"]}',
        catalog_vocab={"one", "two", "three", "four", "five"},
    )
    assert long_name.split() == ["one", "two"]
    assert cap_image_catalog_search_query(
        "white sports bra sleeveless soft fabric"
    ) == "white sports"
    assert assemble_image_catalog_search_query(
        brand_text="Eveline",
        terms=["hand", "cream"],
        catalog_vocab=vocab,
        catalog_brands=brands,
    ) == "Eveline hand cream"


def test_compact_shopper_query_keeps_catalog_words():
    from app.services.whatsapp_media_service import compact_shopper_query

    caption = (
        "L'Oreal Elnett Satin Hairspray, extra hold, gold canister with purple "
        "accents, offers 20% extra free. Suitable for all hair types."
    )
    query = compact_shopper_query(
        caption,
        catalog_vocab={"loreal", "elnett", "hairspray", "serum", "blush"},
    )
    assert "hairspray" in query
    assert "elnett" in query
    assert "canister" not in query
    assert "suitable" not in query
    assert "gold" not in query


def test_parse_vision_result_reads_the_search_query():
    from app.services.whatsapp_media_service import parse_vision_result

    result = parse_vision_result(
        '{"kind": "product", "query": "loreal elnett hairspray",'
        ' "description": "Gold canister of L\'Oreal Elnett Satin Hairspray"}'
    )
    assert result.query == "loreal elnett hairspray"
    assert result.kind == "product"
    assert "Elnett" in result.description


def test_audio_catalog_search_with_vocab_and_shop_pattern():
    with _patch_vocab(_LINGERIE_VOCAB):
        raw = "white bra"
        assert audio_transcript_suggests_catalog_search(raw, catalog_linked=True)
        msg = build_whatsapp_audio_search_message(raw)
        assert "white bra" in msg.lower()


def test_audio_follow_up_appends_previous_context():
    prev = "The image shows a white bra displayed on a mannequin with lace design."
    msg = build_whatsapp_audio_search_message("this one", previous_customer_text=prev)
    assert "mannequin" in msg.lower() or "lace" in msg.lower() or "white bra" in msg.lower()


def test_audio_new_product_query_does_not_append_previous():
    prev = "hand cream Eveline Cosmetics"
    msg = build_whatsapp_audio_search_message("you sell bra", previous_customer_text=prev)
    assert "hand cream" not in msg.lower()
    assert "bra" in msg.lower()
    urdu = build_whatsapp_audio_search_message("یو سیل برا", previous_customer_text=prev)
    assert "hand cream" not in urdu.lower()


def test_audio_you_sell_nighties_triggers_catalog_search():
    transcript = "You sell nighties, short nighties or fancy nighties."
    assert audio_transcript_suggests_catalog_search(transcript, catalog_linked=True)
    msg = build_whatsapp_audio_search_message(transcript)
    assert "nighties" in msg.lower()


def test_vision_generic_product_photo_triggers_catalog_search():
    with _patch_vocab(set()):
        assert vision_image_suggests_catalog_search(
            "",
            "A short pink satin nightdress displayed on a mannequin in a boutique.",
            catalog_linked=True,
        )


def test_vision_image_suggests_catalog_search_with_catalog_vocab():
    with _patch_vocab({"nighty"}):
        assert vision_image_suggests_catalog_search(
            "",
            "Lace trim nighty in peach color hanging on a rack",
            catalog_linked=True,
        )


def test_format_whatsapp_media_context_audio():
    ctx = format_whatsapp_media_context(media_type="audio")
    assert "voice note" in ctx.lower()


def test_project_allows_whatsapp_media_flags():
    enabled = SimpleNamespace(whatsapp_image_enabled=True, whatsapp_voice_in_enabled=False)
    disabled = SimpleNamespace(whatsapp_image_enabled=False, whatsapp_voice_in_enabled=True)
    assert project_allows_whatsapp_media(enabled, "image") is True
    assert project_allows_whatsapp_media(enabled, "audio") is False
    assert project_allows_whatsapp_media(disabled, "image") is False
    assert project_allows_whatsapp_media(disabled, "audio") is True


def test_transcribe_whatsapp_audio_stub():
    mock_client = MagicMock()
    mock_client.audio.transcriptions.create.return_value = SimpleNamespace(text="  need help  ")
    with patch("app.utils.openai_client.openai_client", return_value=mock_client):
        text = transcribe_whatsapp_audio(b"fake-audio", mime_type="audio/ogg")
    assert text == "need help"
    mock_client.audio.transcriptions.create.assert_called_once()


def test_analyze_whatsapp_image_stub():
    mock_response = MagicMock()
    mock_response.choices = [
        MagicMock(
            message=MagicMock(
                content=(
                    '{"kind": "support", "description": "Visible crack on phone screen"}'
                )
            )
        )
    ]
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = mock_response
    with patch("app.utils.openai_client.openai_client", return_value=mock_client):
        vision = analyze_whatsapp_image(b"jpeg-bytes", mime_type="image/jpeg", caption="See this")
    assert "crack" in vision.description.lower()
    assert vision.kind == "support"
    mock_client.chat.completions.create.assert_called_once()


def test_parse_vision_result_falls_back_to_plain_text():
    from app.services.whatsapp_media_service import parse_vision_result

    result = parse_vision_result("Red leather handbag with gold clasp")
    assert result.description == "Red leather handbag with gold clasp"
    assert result.kind == ""


def test_vision_kind_decides_over_wording():
    """The model's own call wins, so no product word list is needed here."""
    with _patch_vocab(set()):
        # Reads like a defect photo, but the model classified it as a product.
        assert vision_image_suggests_catalog_search(
            "",
            "Distressed ripped denim jacket, torn sleeves by design",
            catalog_linked=True,
            vision_kind="product",
        )
        # Reads like a product, but the model saw a support issue.
        assert not vision_image_suggests_catalog_search(
            "",
            "Red leather handbag with gold clasp",
            catalog_linked=True,
            vision_kind="support",
        )


def test_support_photo_with_shop_caption_still_searches():
    with _patch_vocab(set()):
        assert vision_image_suggests_catalog_search(
            "do you have this one",
            "Torn strap on a bag",
            catalog_linked=True,
            vision_kind="support",
        )


def test_speech_language_code_maps_store_language():
    from app.services.whatsapp_media_service import speech_language_code

    assert speech_language_code("ur_roman") == "ur"
    assert speech_language_code("en") == "en"
    assert speech_language_code("") == ""
    assert speech_language_code(None) == ""


def test_transcribe_uses_store_language_only_when_set():
    mock_client = MagicMock()
    mock_client.audio.transcriptions.create.return_value = SimpleNamespace(text="salam")
    with patch("app.utils.openai_client.openai_client", return_value=mock_client):
        transcribe_whatsapp_audio(b"fake-audio", mime_type="audio/ogg")
        assert "language" not in mock_client.audio.transcriptions.create.call_args.kwargs
        transcribe_whatsapp_audio(b"fake-audio", mime_type="audio/ogg", language="ur_roman")
        assert mock_client.audio.transcriptions.create.call_args.kwargs["language"] == "ur"


@pytest.mark.asyncio
async def test_download_whatsapp_media_stub():
    from app.services.whatsapp_media_service import download_whatsapp_media

    meta = {"url": "https://cdn.example/media", "mime_type": "image/jpeg"}
    with patch("httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client_cls.return_value.__aenter__.return_value = mock_client
        meta_resp = MagicMock()
        meta_resp.json.return_value = meta
        meta_resp.raise_for_status = MagicMock()
        data_resp = MagicMock()
        data_resp.content = b"image-data"
        data_resp.raise_for_status = MagicMock()
        mock_client.get.side_effect = [meta_resp, data_resp]
        data, mime = await download_whatsapp_media("token", "mid-1")
    assert data == b"image-data"
    assert mime == "image/jpeg"


def test_generate_support_reply_does_not_touch_search_catalog_products():
    """whatsapp_media_context param exists and search_catalog_products import unchanged."""
    import inspect

    from app.services import support_chat_service

    sig = inspect.signature(support_chat_service.generate_support_reply)
    assert "whatsapp_media_context" in sig.parameters
    assert hasattr(support_chat_service, "search_catalog_products")


def test_refine_image_catalog_search_query_prefers_type_over_satin():
    from app.services.whatsapp_media_service import refine_image_catalog_search_query

    vocab = {"satin", "nighty", "nightgown", "nightie", "lipstick"}
    refined = refine_image_catalog_search_query(
        "satin",
        vision_query="satin nightgown",
        description="A short pink satin nightgown on a mannequin.",
        catalog_vocab=vocab,
    )
    assert refined.lower() != "satin"
    assert "night" in refined.lower()


def test_merge_image_search_with_analysis_uses_analyze_intent():
    from app.services.support_chat_service import QueryAnalysis
    from app.services.whatsapp_media_service import merge_image_search_with_analysis

    analysis = QueryAnalysis(
        search_catalog=True,
        search_intent="women's satin nighty or nightgown",
        product_search_terms=["satin"],
        beta_search_terms=["satin"],
    )
    vocab = {"satin", "nighty", "nightgown", "lipstick", "foundation"}
    merged = merge_image_search_with_analysis(
        "satin",
        analysis,
        catalog_vocab=vocab,
        vision_description="Pink satin nightgown displayed on a mannequin.",
    )
    assert "night" in merged.lower()
    assert merged.lower() != "satin"


def test_merge_image_search_pins_distilled_type_over_elegant():
    from app.services.support_chat_service import QueryAnalysis
    from app.services.whatsapp_media_service import merge_image_search_with_analysis

    analysis = QueryAnalysis(
        search_catalog=True,
        search_intent="women's elegant nighty for personal use",
        product_search_terms=["elegant", "women", "womens"],
        beta_search_terms=["elegant", "women"],
    )
    vocab = {"elegant", "women", "womens", "nighty", "parfum"}
    type_vocab = {"nighty", "nightgown", "parfum", "elegant"}
    merged = merge_image_search_with_analysis(
        "elegant nighty",
        analysis,
        catalog_vocab=vocab,
        product_type_vocab=type_vocab,
        distilled_query="nighty",
        vision_description="Purple elegant satin nighty on mannequin.",
    )
    assert merged.lower() == "nighty"


def test_refine_image_catalog_search_query_pins_distilled_nighty():
    from app.services.whatsapp_media_service import refine_image_catalog_search_query

    vocab = {"elegant", "nighty", "nightgown", "parfum"}
    type_vocab = {"nighty", "nightgown", "parfum", "elegant"}
    refined = refine_image_catalog_search_query(
        "elegant nighty",
        vision_query="elegant purple nighty",
        description="An elegant purple satin nighty with lace straps.",
        catalog_vocab=vocab,
        product_type_vocab=type_vocab,
        distilled_query="nighty",
    )
    assert refined.lower() == "nighty"


def test_rank_type_before_modifier_prefers_type_noun_over_elegant():
    from app.services.whatsapp_media_service import _rank_type_before_modifier

    ranked = _rank_type_before_modifier(
        ["elegant", "nighty", "women"],
        color_parts=set(),
        product_type_vocab={"nighty", "nightgown", "parfum"},
        priority_tokens=["nighty"],
    )
    assert ranked[0] == "nighty"
