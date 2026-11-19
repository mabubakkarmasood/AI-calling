"""Public appointment confirmation (email link)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.chat_appointment_service import confirm_appointment_by_token

logger = logging.getLogger(__name__)
router = APIRouter()


def _html(title: str, message: str, ok: bool) -> str:
    color = "#059669" if ok else "#dc2626"
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{title}</title></head>
<body style="font-family:Arial,sans-serif;max-width:520px;margin:40px auto;padding:24px;">
<h1 style="color:{color};">{title}</h1>
<p>{message}</p>
</body></html>"""


def _run_confirm(db: Session, token: str) -> tuple[bool, str]:
    ok, msg = confirm_appointment_by_token(db, token)
    logger.info(
        "GET /public/appointments/confirm ok=%s token_prefix=%s",
        ok,
        token[:8] if token else "",
    )
    return ok, msg


@router.get("/confirm")
def confirm_appointment_get(
    token: str = Query(..., min_length=8),
    format: str = Query("html", pattern="^(html|json)$"),
    db: Session = Depends(get_db),
):
    ok, msg = _run_confirm(db, token)
    if format == "json":
        return JSONResponse(
            {"ok": ok, "message": msg},
            status_code=200 if ok else 400,
        )
    title = "Appointment confirmed" if ok else "Could not confirm"
    return HTMLResponse(_html(title, msg, ok), status_code=200 if ok else 400)


@router.post("/confirm")
def confirm_appointment_post(
    token: str = Query(..., min_length=8),
    db: Session = Depends(get_db),
):
    ok, msg = confirm_appointment_by_token(db, token)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}
