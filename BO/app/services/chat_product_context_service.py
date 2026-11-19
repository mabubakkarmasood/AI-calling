"""Product-card context replies (deictic + affirmative) without catalog alpha/beta/gemma search."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

_NO_MATCH_FORBIDDEN = re.compile(
    r"\b(couldn't find|could not find|no exact match|didn't find an exact|"
    r"no match for)\b",
    re.I,
)

_DEICTIC_RE = re.compile(
    r"\b("
    r"what\s+is\s+this|what'?s\s+this|what\s+does\s+this\s+do|"
    r"what\s+is\s+that|what'?s\s+that|what\s+does\s+that\s+do|"
    r"what\s+is\s+it|what\s+does\s+it\s+do|"
    r"tell\s+me\s+(?:more\s+)?about\s+(?:this|that|it)|"
    r"explain\s+(?:this|that|it)"
    r")\b",
    re.I,
)

_AFFIRMATIVE_RE = re.compile(
    r"^(yes|yeah|yep|yup|ok|okay|sure|correct|right|please)[\s!.?]*$",
    re.I,
)

_SHORT_CLARIFY_RE = re.compile(
    r"^(website\s+chat|whatsapp|phone|voice|embed|website|web\s+chat)[\s!.?]*$",
    re.I,
)

_OR_QUESTION_RE = re.compile(
    r"(?:^|[.!?]\s*)([^.?!]*\bor\b[^.?]*\?)\s*$",
    re.I | re.DOTALL,
)


@dataclass
class ContextualProductReply:
    text: str
    reply_mode: str = "explain"
    input_tokens: int = 0
    output_tokens: int = 0
    selected_product: dict[str, str] | None = None
    products: list[dict[str, Any]] | None = None


def is_deictic_product_question(message: str) -> bool:
    text = (message or "").strip()
    if not text:
        return False
    return bool(_DEICTIC_RE.search(text))


def is_affirmative_short_reply(message: str) -> bool:
    text = (message or "").strip()
    if not text:
        return False
    return bool(_AFFIRMATIVE_RE.match(text))


def is_short_channel_clarify(message: str) -> bool:
    text = (message or "").strip()
    if not text or len(text.split()) > 4:
        return False
    return bool(_SHORT_CLARIFY_RE.match(text))


def bot_prompt_from_assistant_text(text: str) -> dict[str, Any]:
    """Capture A-or-B style questions for bare 'yes' follow-ups."""
    raw = (text or "").strip()
    if not raw or "?" not in raw:
        return {}
    m = _OR_QUESTION_RE.search(raw)
    if m:
        question = m.group(1).strip()
        parts = re.split(r"\bor\b", question, flags=re.I)
        options: list[str] = []
        for part in parts:
            chunk = re.sub(r"\?+$", "", part).strip(" ,;:")
            if chunk and len(chunk) > 3:
                options.append(chunk[:240])
        if options:
            return {"text": question[:500], "options": options[:4]}
    tail = raw[-400:] if len(raw) > 400 else raw
    if tail.rstrip().endswith("?"):
        return {"text": tail.strip(), "options": []}
    return {}


def _last_assistant_turn(history: list[dict[str, str]] | None) -> str:
    if not history:
        return ""
    for turn in reversed(history):
        if (turn.get("role") or "").lower() in ("assistant", "ai", "human"):
            body = (turn.get("content") or "").strip()
            if body:
                return body
    return ""


def resolve_affirmative_user_intent(
    message: str,
    *,
    conversation_history: list[dict[str, str]] | None,
    last_bot_prompt: dict[str, Any] | None,
) -> str | None:
    """Turn 'yes' into a concrete ask using the prior bot question."""
    if not is_affirmative_short_reply(message) and not is_short_channel_clarify(message):
        return None
    prompt = last_bot_prompt or {}
    options = prompt.get("options") or []
    if is_affirmative_short_reply(message) and len(options) >= 1:
        first = str(options[0]).strip()
        return f"The customer said yes. Answer this prior offer in detail: {first}"
    if is_short_channel_clarify(message):
        channel = (message or "").strip()
        return (
            f"The customer chose this channel for customer service: {channel}. "
            "Explain how Advancall supports it using only provided facts."
        )
    prior = _last_assistant_turn(conversation_history)
    if prior and is_affirmative_short_reply(message):
        return (
            "The customer said yes to your previous question. "
            f"Your previous message was: {prior[:800]}\n"
            "Answer affirmatively with helpful detail; do not say you could not find a match."
        )
    return None


def _product_facts_block(product: dict[str, Any]) -> str:
    name = str(product.get("name") or "Product")
    desc = str(product.get("description") or "").strip()
    price = product.get("discount_price") if product.get("discount_price") is not None else product.get("price")
    currency = str(product.get("currency") or "USD").upper()
    lines = [f"Product: {name}"]
    if desc:
        lines.append(f"Description: {desc[:2000]}")
    if price is not None:
        lines.append(f"Price: {currency} {price}")
    checkout = product.get("checkout_url") or product.get("url")
    if checkout:
        lines.append(f"Store link: {checkout}")
    return "\n".join(lines)


def _strip_forbidden_no_match(text: str) -> str:
    out = (text or "").strip()
    if _NO_MATCH_FORBIDDEN.search(out):
        return (
            "Here is what I can share from our product details. "
            "Tell me if you want pricing, trial steps, or how it fits your setup."
        )
    return out


def _generate_context_reply(
    client: Any,
    *,
    tenant: Any,
    project: Any,
    user_message: str,
    instruction: str,
    facts: str,
    kb_context: str,
    model: str,
) -> tuple[str, int, int]:
    from app.services.support_chat_service import _system_prompt

    system = _system_prompt(tenant, project)
    user_content = (
        f"{instruction}\n\n"
        f"Facts (only source — do not invent):\n{facts}\n"
    )
    if kb_context.strip():
        user_content += f"\nStore documentation:\n{kb_context.strip()[:4000]}\n"
    user_content += (
        f"\nCustomer message: {user_message}\n\n"
        "Write 2-4 warm, clear sentences. Never say you could not find an exact match "
        "or that nothing matched. Do not mention catalog, database, or search."
    )
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_content},
        ],
        max_tokens=400,
        temperature=0.2,
    )
    usage = response.usage
    text = _strip_forbidden_no_match(
        (response.choices[0].message.content or "").strip()
    )
    return (
        text,
        int(usage.prompt_tokens or 0) if usage else 0,
        int(usage.completion_tokens or 0) if usage else 0,
    )


def _query_product_kb(
    tenant: Any,
    project: Any,
    query: str,
) -> str:
    from app.services.support_chat_service import fetch_chat_kb_context

    return fetch_chat_kb_context(tenant, query, project)


def try_product_context_reply(
    *,
    db: Any,
    tenant: Any,
    project: Any,
    message: str,
    catalog_id: Any,
    channel: str | None,
    recent_products: list[dict[str, str]],
    recent_product_ids: list[str],
    conversation_history: list[dict[str, str]] | None,
    last_bot_prompt: dict[str, Any] | None,
    reply_model: str,
) -> Optional[ContextualProductReply]:
    """
    Early exit for explain-this / yes — does not invoke catalog search router.
    Returns None when the normal alpha/beta/gemma pipeline should run.
    """
    text = (message or "").strip()
    if not text or not catalog_id:
        return None

    deictic = is_deictic_product_question(text)
    affirmative = is_affirmative_short_reply(text)
    channel_pick = is_short_channel_clarify(text)
    if not (deictic or affirmative or channel_pick):
        return None

    if deictic and not recent_product_ids:
        return None

    aff_intent = None
    if affirmative or channel_pick:
        aff_intent = resolve_affirmative_user_intent(
            text,
            conversation_history=conversation_history,
            last_bot_prompt=last_bot_prompt,
        )
        if not aff_intent:
            return None

    from uuid import UUID

    from app.utils.openai_client import openai_client
    from app.services.support_chat_service import _hydrate_product_ids

    try:
        cid = UUID(str(catalog_id))
    except (ValueError, TypeError):
        return None

    hydrated: list[dict[str, Any]] = []
    if recent_product_ids:
        focus_id = str(recent_product_ids[0])
        if recent_products and (recent_products[0].get("id") or "").strip():
            focus_id = str(recent_products[0]["id"])
        hydrated = _hydrate_product_ids(db, cid, [focus_id], channel=channel)
        if not hydrated and deictic:
            return None

    product = hydrated[0] if hydrated else {}
    product_name = str(
        product.get("name")
        or (recent_products[0].get("name") if recent_products else "")
        or "Product"
    )

    if aff_intent:
        kb_q = aff_intent[:300]
        instruction = aff_intent
        reply_mode = "chat"
    elif deictic:
        kb_q = f"{product_name} {text}"
        instruction = (
            f"Explain what {product_name} does and who it is for, using the product description "
            "and store documentation."
        )
        reply_mode = "explain"
    else:
        return None

    kb_context = _query_product_kb(tenant, project, kb_q)
    facts = _product_facts_block(product) if product else f"Product context: {product_name}"
    client = openai_client()
    body, in_tok, out_tok = _generate_context_reply(
        client,
        tenant=tenant,
        project=project,
        user_message=text,
        instruction=instruction,
        facts=facts,
        kb_context=kb_context,
        model=reply_model,
    )
    selected = None
    if product.get("id"):
        selected = {"id": str(product["id"]), "name": product_name}
    return ContextualProductReply(
        text=body,
        reply_mode=reply_mode,
        input_tokens=in_tok,
        output_tokens=out_tok,
        selected_product=selected,
        products=None,
    )