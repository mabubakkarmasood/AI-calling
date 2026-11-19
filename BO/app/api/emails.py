"""
Email sending API endpoints.
Uses the tenant's connected Gmail account to send emails.
"""
import logging
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import and_, exists, or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.call import Call
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.models.list import List as ListModel
from app.models.user import User
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()
logger = logging.getLogger(__name__)

BULK_EMAIL_LIMIT = 1000  # Max recipients per bulk send

TERMINAL_CALL_STATUSES = ("completed", "no_answer", "busy", "voicemail", "failed")
_STALE_LEAD_STATUSES = frozenset({"new", "queued", "calling"})


def _effective_lead_status(lead: Lead, last_call: Call | None) -> str:
    """Derive display status from the latest call when lead row was never synced (e.g. webhook missed)."""
    if last_call and (lead.status or "new") in _STALE_LEAD_STATUSES:
        if last_call.status in ("no_answer", "busy", "voicemail"):
            return "no_answer"
        if last_call.status == "failed":
            return "failed"
        if last_call.status == "completed":
            return "contacted" if last_call.started_at else "no_answer"
    return lead.status or "new"


def _sync_lead_from_last_call(lead: Lead, last_call: Call | None, db: Session) -> bool:
    """Backfill lead fields when Twilio webhooks did not update the lead row."""
    dirty = False
    effective = _effective_lead_status(lead, last_call)
    if effective != (lead.status or "new"):
        lead.status = effective
        dirty = True
    if last_call:
        dialed_at = last_call.ended_at or last_call.created_at
        if dialed_at and (not lead.last_called_at or dialed_at > lead.last_called_at):
            lead.last_called_at = dialed_at
            dirty = True
        if (lead.call_attempts or 0) < 1:
            lead.call_attempts = (
                db.query(Call)
                .filter(Call.lead_id == lead.id, Call.tenant_id == lead.tenant_id)
                .count()
            )
            dirty = True
    return dirty


class SendEmailRequest(BaseModel):
    lead_ids: List[UUID]
    subject: str
    body: str


class BulkEmailRequest(BaseModel):
    list_ids: Optional[List[UUID]] = None  # Send to leads in these lists
    lead_ids: Optional[List[UUID]] = None  # Or specific lead IDs
    industry_filter: Optional[str] = None  # Filter by industry (e.g. "cleaning", "car dealership")
    subject: str
    body: str
    use_ai_personalization: bool = True  # AI personalizes name, company, industry per recipient


class GenerateEmailRequest(BaseModel):
    lead_ids: List[UUID]
    purpose: str = "follow_up"
    tone: str = "professional"
    context: Optional[str] = None


class EmailResponse(BaseModel):
    sent: int
    failed: int
    errors: List[str]


class GeneratedEmail(BaseModel):
    subject: str
    body: str


class TestEmailSettingsRequest(BaseModel):
    to_email: Optional[str] = None


class TestEmailSettingsResponse(BaseModel):
    ok: bool
    sent_to: str


@router.post("/test-settings", response_model=TestEmailSettingsResponse)
async def test_email_settings(
    req: TestEmailSettingsRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Send a test message using Bulk Email provider settings (SMTP, SendGrid, etc.)."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    from app.services.tenant_email_service import send_tenant_email, is_email_configured
    if not is_email_configured(tenant):
        raise HTTPException(
            status_code=400,
            detail="Configure email in Bulk Email: choose provider and set Send from address.",
        )

    to = (req.to_email or tenant.sending_email or current_user.email or "").strip()
    if not to or "@" not in to:
        raise HTTPException(status_code=400, detail="Provide a valid test recipient email.")

    body = (
        f"This is a test email from {tenant.name} via Advancall Bulk Email settings.\n"
        "If you received this, outbound mail is configured correctly."
    )
    try:
        await send_tenant_email(
            tenant,
            to,
            f"Advancall test email - {tenant.name}",
            body,
            db,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return TestEmailSettingsResponse(ok=True, sent_to=to)


@router.post("/send", response_model=EmailResponse)
async def send_email_to_leads(
    req: SendEmailRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Send an email to one or more leads via Gmail API."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    from app.services.tenant_email_service import send_tenant_email, is_email_configured
    if not is_email_configured(tenant):
        raise HTTPException(
            status_code=400,
            detail="Configure email in Bulk Email: choose provider (Gmail, SMTP, SendGrid, Brevo) and set Send from address.",
        )

    sent = 0
    failed = 0
    errors = []

    for lead_id in req.lead_ids:
        lead = db.query(Lead).filter(
            Lead.id == lead_id, Lead.tenant_id == tenant_id
        ).first()
        if not lead:
            errors.append(f"Lead {lead_id} not found")
            failed += 1
            continue
        if not lead.email:
            errors.append(f"{lead.name}: no email address")
            failed += 1
            continue

        personalized_body = req.body.replace("{{name}}", lead.name or "")
        personalized_body = personalized_body.replace("{{company}}", lead.company or "")
        personalized_body = personalized_body.replace("{{title}}", lead.title or "")

        personalized_subject = req.subject.replace("{{name}}", lead.name or "")
        personalized_subject = personalized_subject.replace("{{company}}", lead.company or "")

        try:
            await send_tenant_email(tenant, lead.email, personalized_subject, personalized_body, db)
            sent += 1
            logger.info(f"Email sent to {lead.email} ({lead.name})")
        except Exception as e:
            errors.append(f"{lead.name} ({lead.email}): {str(e)}")
            failed += 1
            logger.error(f"Failed to send email to {lead.email}: {e}")

    return EmailResponse(sent=sent, failed=failed, errors=errors)


def _personalize_with_ai(tenant_id: UUID, subject: str, body: str, lead: Lead, db: Session) -> tuple[str, str]:
    """Use AI to personalize subject and body for this lead."""
    from app.config import get_settings
    from app.utils.openai_client import openai_client
    import json

    settings = get_settings()
    client = openai_client()

    prompt = f"""Personalize this email for ONE recipient. Replace placeholders with their actual data.
Recipient: name={lead.name or 'there'}, company={lead.company or 'their company'}, industry={lead.industry or 'their industry'}, title={lead.title or ''}

Original subject: {subject}
Original body: {body}

Rules:
- Use their real name, company, industry, title where relevant
- Keep the same tone and structure
- Make it feel personal, not templated
- Return JSON: {{"subject": "...", "body": "..."}}"""

    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You personalize sales emails. Return only valid JSON."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=800,
            response_format={"type": "json_object"},
        )
        result = json.loads(resp.choices[0].message.content or "{}")
        try:
            tokens_used = (resp.usage.total_tokens or 0) if resp.usage else 0
            if tokens_used > 0:
                from app.services.usage_service import UsageService
                UsageService(db).increment_tokens(tenant_id, tokens_used)
        except Exception as _te:
            logger.warning("email personalization: failed to increment token usage: %s", _te)
        return (result.get("subject", subject), result.get("body", body))
    except Exception as e:
        logger.warning(f"AI personalization failed for {lead.email}: {e}")
        # Fallback to simple placeholder replacement
        subj = subject.replace("{{name}}", lead.name or "").replace("{{company}}", lead.company or "").replace("{{industry}}", lead.industry or "")
        bdy = body.replace("{{name}}", lead.name or "").replace("{{company}}", lead.company or "").replace("{{industry}}", lead.industry or "").replace("{{title}}", lead.title or "")
        return (subj, bdy)


@router.post("/bulk-send", response_model=EmailResponse)
async def bulk_send_email(
    req: BulkEmailRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Send bulk email with AI personalization. Max 1000 recipients per send."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    from app.services.tenant_email_service import send_tenant_email, is_email_configured
    if not is_email_configured(tenant):
        raise HTTPException(
            status_code=400,
            detail="Configure email in Bulk Email: choose provider (Gmail, SMTP, SendGrid, Brevo) and set Send from address.",
        )

    # Build lead query
    query = db.query(Lead).filter(
        Lead.tenant_id == tenant_id,
        Lead.email.isnot(None),
        Lead.email != "",
    )

    if req.list_ids:
        from app.models.list import lead_list_association
        query = query.join(lead_list_association, Lead.id == lead_list_association.c.lead_id).filter(
            lead_list_association.c.list_id.in_(req.list_ids)
        ).distinct()
    elif req.lead_ids:
        query = query.filter(Lead.id.in_(req.lead_ids))

    if req.industry_filter:
        search_term = f"%{req.industry_filter}%"
        query = query.filter(Lead.industry.ilike(search_term))

    leads = query.limit(BULK_EMAIL_LIMIT + 1).all()
    if len(leads) > BULK_EMAIL_LIMIT:
        raise HTTPException(
            status_code=400,
            detail=f"Too many recipients ({len(leads)}). Maximum is {BULK_EMAIL_LIMIT} per send.",
        )
    if not leads:
        raise HTTPException(status_code=400, detail="No leads with email addresses found for the selected criteria.")

    from app.services.feature_usage_registry import FeatureUsageRegistry

    reg = FeatureUsageRegistry(db)
    tenant_row = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    cur = reg.measure_usage(tenant_row, "bulk_email") if tenant_row else 0
    allowed, err_msg, cur, lim = reg.check_allowed(
        tenant_id, "bulk_email", current_override=cur + len(leads) - 1
    )
    if not allowed:
        raise HTTPException(
            status_code=402,
            detail={
                "error": err_msg,
                "feature": "bulk_email",
                "current_usage": cur,
                "limit": lim,
                "upgrade_url": "/billing",
            },
        )

    sent = 0
    failed = 0
    errors = []

    for lead in leads:
        if not lead.email or "@" not in lead.email:
            continue
        try:
            if req.use_ai_personalization:
                subj, bdy = _personalize_with_ai(tenant_id, req.subject, req.body, lead, db)
            else:
                subj = req.subject.replace("{{name}}", lead.name or "").replace("{{company}}", lead.company or "").replace("{{industry}}", lead.industry or "")
                bdy = req.body.replace("{{name}}", lead.name or "").replace("{{company}}", lead.company or "").replace("{{industry}}", lead.industry or "").replace("{{title}}", lead.title or "")

            await send_tenant_email(tenant, lead.email, subj, bdy, db)
            sent += 1
            try:
                from app.services.usage_service import UsageService
                UsageService(db).increment_feature_usage_json(tenant_id, "bulk_email", 1)
            except Exception as _ue:
                logger.warning("bulk_email: failed to increment usage: %s", _ue)
            logger.info(f"Bulk email sent to {lead.email} ({lead.name})")
        except Exception as e:
            errors.append(f"{lead.name} ({lead.email}): {str(e)}")
            failed += 1
            logger.error(f"Bulk email failed for {lead.email}: {e}")

    return EmailResponse(sent=sent, failed=failed, errors=errors)


@router.get("/email-lists")
def get_email_lists(
    industry: Optional[str] = Query(None, description="Filter by industry"),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get leads with email grouped by industry for bulk email campaigns."""
    query = db.query(Lead).filter(
        Lead.tenant_id == tenant_id,
        Lead.email.isnot(None),
        Lead.email != "",
    )
    if industry:
        query = query.filter(Lead.industry.ilike(f"%{industry}%"))

    leads = query.order_by(Lead.industry, Lead.name).all()

    # Group by industry
    by_industry: dict[str, list] = {}
    for lead in leads:
        ind = (lead.industry or "Other").strip() or "Other"
        if ind not in by_industry:
            by_industry[ind] = []
        by_industry[ind].append({
            "id": str(lead.id),
            "name": lead.name,
            "email": lead.email,
            "company": lead.company,
            "industry": lead.industry,
            "title": lead.title,
        })

    # Also get lists with email counts
    lists = db.query(ListModel).filter(ListModel.tenant_id == tenant_id).all()
    list_data = []
    for lst in lists:
        with_email = sum(1 for l in lst.leads if l.email and "@" in (l.email or ""))
        list_data.append({
            "id": str(lst.id),
            "name": lst.name,
            "description": lst.description,
            "total_leads": len(lst.leads),
            "leads_with_email": with_email,
        })

    return {
        "by_industry": by_industry,
        "lists": list_data,
        "total_with_email": len(leads),
    }


@router.post("/generate", response_model=GeneratedEmail)
async def generate_followup_email(
    req: GenerateEmailRequest,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Generate a follow-up email using AI based on lead data and call history."""
    from app.config import get_settings
    settings = get_settings()

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    lead_details = []
    for lead_id in req.lead_ids[:5]:
        lead = db.query(Lead).filter(
            Lead.id == lead_id, Lead.tenant_id == tenant_id
        ).first()
        if lead:
            from app.models.call import Call
            last_call = db.query(Call).filter(
                Call.lead_id == lead.id
            ).order_by(Call.created_at.desc()).first()

            lead_details.append({
                "name": lead.name,
                "company": lead.company or "Unknown",
                "title": lead.title or "",
                "status": lead.status,
                "call_summary": last_call.summary if last_call else None,
                "interest_level": last_call.interest_level if last_call else None,
                "meeting_time": last_call.meeting_time.isoformat() if last_call and last_call.meeting_time else None,
            })

    if not lead_details:
        raise HTTPException(status_code=400, detail="No valid leads found")

    try:
        from app.utils.openai_client import openai_client
        import json

        client = openai_client()

        prompt = f"""Generate a professional {req.purpose.replace('_', ' ')} email for a sales follow-up.

Company: {tenant.name}
Company Description: {tenant.company_description or 'Professional services company'}
Tone: {req.tone}
{f'Additional context: {req.context}' if req.context else ''}

Lead details (sample):
{json.dumps(lead_details[:3], indent=2)}

Requirements:
- Use {{{{name}}}}, {{{{company}}}}, {{{{title}}}} as placeholders for personalization
- Keep it concise (3-5 short paragraphs)
- Include a clear call-to-action
- Sound human and professional, not robotic
- If follow-up after a call, reference the conversation naturally

Return JSON: {{"subject": "...", "body": "..."}}"""

        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a professional sales email writer. Return only valid JSON."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=600,
            response_format={"type": "json_object"},
        )

        result = json.loads(response.choices[0].message.content)
        return GeneratedEmail(
            subject=result.get("subject", "Follow-up"),
            body=result.get("body", ""),
        )
    except Exception as e:
        logger.error(f"Failed to generate email: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate email: {str(e)}")


@router.get("/followup-leads")
def get_followup_leads(
    page: int = 1,
    page_size: int = 50,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Leads with at least one finished call - driven by call rows, not stale lead.status."""
    terminal_call_exists = exists().where(
        and_(
            Call.lead_id == Lead.id,
            Call.tenant_id == tenant_id,
            Call.status.in_(TERMINAL_CALL_STATUSES),
        )
    )
    query = db.query(Lead).filter(
        Lead.tenant_id == tenant_id,
        terminal_call_exists,
    )

    if status_filter == "no_answer":
        query = query.filter(
            exists().where(
                and_(
                    Call.lead_id == Lead.id,
                    Call.tenant_id == tenant_id,
                    Call.status.in_(("no_answer", "busy", "voicemail")),
                )
            )
        )
    elif status_filter == "contacted":
        query = query.filter(
            or_(
                Lead.status == "contacted",
                exists().where(
                    and_(
                        Call.lead_id == Lead.id,
                        Call.tenant_id == tenant_id,
                        Call.status == "completed",
                        Call.started_at.isnot(None),
                    )
                ),
            )
        )
    elif status_filter:
        query = query.filter(Lead.status == status_filter)

    if search:
        search_term = f"%{search}%"
        query = query.filter(
            (Lead.name.ilike(search_term)) |
            (Lead.email.ilike(search_term)) |
            (Lead.company.ilike(search_term))
        )

    total = query.count()
    leads = query.order_by(Lead.last_called_at.desc().nullslast(), Lead.updated_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size).all()

    result = []
    status_dirty = False
    for lead in leads:
        last_call = (
            db.query(Call)
            .filter(Call.lead_id == lead.id, Call.tenant_id == tenant_id)
            .order_by(Call.created_at.desc())
            .first()
        )
        if _sync_lead_from_last_call(lead, last_call, db):
            status_dirty = True
        display_status = lead.status or "new"

        result.append({
            "id": str(lead.id),
            "name": lead.name,
            "email": lead.email,
            "phone": lead.phone,
            "company": lead.company,
            "title": lead.title,
            "status": display_status,
            "call_attempts": lead.call_attempts,
            "last_called_at": lead.last_called_at.isoformat() if lead.last_called_at else None,
            "meeting_time": lead.meeting_time.isoformat() if lead.meeting_time else None,
            "last_call_summary": last_call.summary if last_call else None,
            "interest_level": last_call.interest_level if last_call else None,
            "last_call_notes": last_call.client_response if last_call else None,
        })

    if status_dirty:
        db.commit()

    return {"leads": result, "total": total, "page": page, "page_size": page_size}
