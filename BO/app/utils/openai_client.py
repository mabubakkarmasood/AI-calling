"""Single place to build OpenAI clients with sane network limits.

The SDK defaults to a 600s timeout, which is long enough for one stuck call to
hold a worker thread (and its DB connection) for ten minutes.
"""
from __future__ import annotations

from app.config import get_settings


def openai_client(*, timeout: float | None = None, max_retries: int | None = None):
    from openai import OpenAI

    settings = get_settings()
    return OpenAI(
        api_key=settings.OPENAI_API_KEY,
        timeout=settings.OPENAI_TIMEOUT_SECONDS if timeout is None else timeout,
        max_retries=settings.OPENAI_MAX_RETRIES if max_retries is None else max_retries,
    )


def async_openai_client(*, timeout: float | None = None, max_retries: int | None = None):
    from openai import AsyncOpenAI

    settings = get_settings()
    return AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY,
        timeout=settings.OPENAI_TIMEOUT_SECONDS if timeout is None else timeout,
        max_retries=settings.OPENAI_MAX_RETRIES if max_retries is None else max_retries,
    )
