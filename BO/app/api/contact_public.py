"""Public website contact form — no auth."""
from __future__ import annotations

import logging
import time
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.website_contact_submission import WebsiteContactSubmission
from fastapi import Depends

logger = logging.getLogger(__name__)

router = APIRouter()

ALLOWED_TOPICS = frozenset({"sales", "support", "partnership", "other"})


class ContactSubmitRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    email: EmailStr
    company: str | None = Field(default=None, max_length=200)
    topic: str = Field(default="sales", max_length=32)
    message: str = Field(..., min_length=1, max_length=5000)
    source_path: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=200)


class ContactSubmitResponse(BaseModel):
    ok: bool = True
    id: str


def _client_ip(request: Request) -> str | None:
    return request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or (
        request.client.host if request.client else None
    )


def _contact_rate_limit_ok(client_ip: str | None) -> tuple[bool, int]:
    try:
        from app.utils.cache import cache_client

        client = cache_client
    except Exception:
        return True, 0
    if not client:
        return True, 0
    ip = (client_ip or "unknown").strip() or "unknown"
    minute = int(time.time() // 60)
    key = f"public:contact:ip:{ip}:{minute}"
    try:
        count = client.incr(key)
        if count == 1:
            client.expire(key, 120)
        if count > 8:
            return False, 60 - (int(time.time()) % 60)
        return True, 0
    except Exception as e:
        logger.warning("contact rate limit error: %s", e)
        return True, 0


@router.post("/submit", response_model=ContactSubmitResponse)
def submit_contact(
    body: ContactSubmitRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    if body.website:
        return ContactSubmitResponse(ok=True, id="")

    allowed, retry_after = _contact_rate_limit_ok(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many messages. Please try again in {max(1, retry_after)} seconds.",
        )

    topic = (body.topic or "sales").strip().lower()
    if topic not in ALLOWED_TOPICS:
        topic = "other"

    row = WebsiteContactSubmission(
        name=body.name.strip(),
        email=body.email.strip().lower(),
        company=(body.company.strip() if body.company else None) or None,
        topic=topic,
        message=body.message.strip(),
        status="new",
        source_path=(body.source_path or "/contact")[:255],
        ip_address=_client_ip(request),
        user_agent=(request.headers.get("User-Agent") or "")[:512] or None,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("Website contact submission %s from %s", row.id, row.email)
    return ContactSubmitResponse(ok=True, id=str(row.id))
