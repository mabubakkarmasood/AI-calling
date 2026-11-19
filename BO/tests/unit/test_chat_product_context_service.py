from app.services.chat_product_context_service import (
    bot_prompt_from_assistant_text,
    is_affirmative_short_reply,
    is_deictic_product_question,
    resolve_affirmative_user_intent,
)


def test_deictic_phrases():
    assert is_deictic_product_question("what does this do")
    assert is_deictic_product_question("What is this")
    assert is_deictic_product_question("tell me about it")
    assert not is_deictic_product_question("1M chat tokens add-on")


def test_affirmative_short():
    assert is_affirmative_short_reply("yes")
    assert is_affirmative_short_reply("Yeah!")
    assert not is_affirmative_short_reply("yes I want the addon")


def test_bot_prompt_captures_or_question():
    text = (
        "Would you like details on how integration works with your current tools, "
        "or info about specific automation features?"
    )
    captured = bot_prompt_from_assistant_text(text)
    assert captured.get("options")
    assert len(captured["options"]) >= 2


def test_yes_resolves_to_first_option():
    prompt = {
        "text": "integration or automation?",
        "options": [
            "details on how integration works with your current tools",
            "info about specific automation features",
        ],
    }
    intent = resolve_affirmative_user_intent(
        "yes",
        conversation_history=[],
        last_bot_prompt=prompt,
    )
    assert intent is not None
    assert "integration" in intent.lower()
    assert "exact match" not in intent.lower()