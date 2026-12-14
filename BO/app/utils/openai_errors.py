"""Classify OpenAI API / Realtime websocket errors without importing the voice stack."""


def is_openai_quota_error(exc: BaseException | str) -> bool:
    text = str(exc).lower()
    return any(
        token in text
        for token in (
            "insufficient_quota",
            "credit_balance_exhausted",
            "exceeded your current quota",
            "billing_not_active",
        )
    )
