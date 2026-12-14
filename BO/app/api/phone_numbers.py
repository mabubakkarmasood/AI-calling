"""
Phone number management using Twilio directly.
Companies buy or select a Twilio phone number that the AI agent calls FROM.
"""
import re
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.utils.auth_utils import get_current_user
from app.utils.tenant_context import get_current_tenant_id

router = APIRouter()

_NUMBER_TAKEN_MESSAGE = "This phone number is already assigned to another account."


class SearchNumbersRequest(BaseModel):
    area_code: str = "415"
    country: str = "US"


class BuyNumberRequest(BaseModel):
    phone_number: str  # The exact number to buy, from search results


class SetNumberRequest(BaseModel):
    phone_number_sid: str  # Twilio Phone Number SID


class ClaimNumberRequest(BaseModel):
    phone_number: str
    phone_number_sid: Optional[str] = None


@router.get("/current")
def get_current_phone_number(
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Get the tenant's currently configured outbound phone number (auto-provisioned or manual)."""
    from app.schemas.phone_number import PhoneNumberStatusResponse
    from app.services.phone_number_inventory import PhoneNumberInventoryService
    
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        return PhoneNumberStatusResponse(phone_number=None, status="none")
    
    # Check for auto-provisioned number first
    if tenant.auto_provisioned_phone_number_id:
        inventory = PhoneNumberInventoryService(db)
        phone_number = inventory.get_tenant_number(tenant_id)
        if phone_number:
            return PhoneNumberStatusResponse(
                phone_number=phone_number.phone_number,
                status=tenant.phone_number_status or "active",
                region=phone_number.region,
                provider=phone_number.provider.value,
                assigned_at=phone_number.assigned_at,
                released_at=phone_number.released_at,
                is_auto_provisioned=True,  # This is auto-provisioned
            )
    
    # Fall back to manual number (not auto-provisioned)
    if tenant.outbound_phone_number:
        return PhoneNumberStatusResponse(
            phone_number=tenant.outbound_phone_number,
            status="active",  # Manual number is always "active" if set
            region="US",  # Default
            provider="twilio",
            is_auto_provisioned=False,  # This is manual
        )
    
    # No number configured
    return PhoneNumberStatusResponse(
        phone_number=None,
        status="none",
        region=None,
        provider=None,
        is_auto_provisioned=False,
    )


@router.post("/search")
def search_available_numbers(
    request: SearchNumbersRequest,
    current_user: User = Depends(get_current_user),
    tenant_id: UUID = Depends(get_current_tenant_id),
    db: Session = Depends(get_db),
):
    """Search for available phone numbers to purchase from Twilio."""
    from app.services.calling_service import CallingService

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    svc = CallingService(tenant)
    try:
        numbers = svc.list_available_numbers(area_code=request.area_code, country=request.country)
        hint = None
        if not numbers:
            hint = (
                "Twilio returned no inventory for that area code. Try another code (e.g. 512, 646), "
                "search toll-free, or upgrade a Twilio trial account if purchases are blocked."
            )
        return {"numbers": numbers, "hint": hint}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to search numbers: {str(e)}")


def _is_localhost_url(url: str) -> bool:
    """Check if URL is localhost - Twilio cannot reach it."""
    if not url:
        return True
    lower = url.lower().strip()
    return "localhost" in lower or "127.0.0.1" in lower


@router.post("/buy")
def buy_phone_number(
    request: BuyNumberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Buy a phone number from Twilio.
    First use /search to find available numbers, then pass the exact number here.
    Cost: ~$1.15/month billed through your Twilio account.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can buy phone numbers")

    from app.config import get_settings
    settings = get_settings()
    if _is_localhost_url(settings.WEBHOOK_BASE_URL):
        raise HTTPException(
            status_code=400,
            detail=(
                "WEBHOOK_BASE_URL cannot be localhost. Twilio needs a public URL to send call webhooks. "
                "For local development: 1) Install ngrok (ngrok.com), 2) Run 'ngrok http 8000', "
                "3) Set WEBHOOK_BASE_URL in .env to your ngrok URL (e.g. https://abc123.ngrok-free.app), "
                "4) Restart the backend."
            ),
        )

    from app.services.calling_service import CallingService
    from twilio.base.exceptions import TwilioRestException

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    svc = CallingService(tenant)
    from app.services.phone_number_claim import PhoneNumberTakenError

    try:
        result = svc.buy_phone_number(
            phone_number=request.phone_number,
            tenant_id=str(current_user.tenant_id),
            db=db,
        )
        return {
            "message": "Phone number added to your account",
            "phone_number": result["phone_number"],
            "sid": result["sid"],
        }
    except PhoneNumberTakenError:
        raise HTTPException(status_code=409, detail=_NUMBER_TAKEN_MESSAGE)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except TwilioRestException as e:
        if getattr(e, "code", None) in (21404, "21404"):
            raise HTTPException(
                status_code=400,
                detail="Your telephony account is in trial mode and cannot purchase numbers. Please upgrade billing to continue.",
            )
        raw = getattr(e, "msg", None) or getattr(e, "message", "") or str(e)
        msg = re.sub(r"\x1b\[[0-9;]*m", "", str(raw))
        raise HTTPException(status_code=400, detail=msg)
    except Exception as e:
        msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e))
        raise HTTPException(status_code=500, detail=f"Failed to add number: {msg}")


@router.get("/owned")
def list_owned_numbers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List phone numbers for this tenant's Twilio account (not other tenants on shared inventory)."""
    from app.services.calling_service import CallingService

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    svc = CallingService(tenant)
    try:
        numbers = svc.list_owned_numbers_for_tenant(tenant, db)
        return {"numbers": numbers}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list numbers: {str(e)}")


@router.post("/set")
def set_phone_number(
    request: SetNumberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Assign an existing Twilio number to this tenant."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage phone numbers")

    from app.services.calling_service import CallingService
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    svc = CallingService(tenant)
    from app.services.phone_number_claim import PhoneNumberTakenError

    try:
        result = svc.set_phone_number(
            phone_number_sid=request.phone_number_sid,
            tenant_id=str(current_user.tenant_id),
            db=db,
        )
        return {
            "message": "Phone number assigned",
            "phone_number": result["phone_number"],
            "sid": result["sid"],
        }
    except PhoneNumberTakenError:
        raise HTTPException(status_code=409, detail=_NUMBER_TAKEN_MESSAGE)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to set number: {str(e)}")


@router.post("/claim")
def claim_phone_number(
    request: ClaimNumberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Assign a number from your account or the shared pool to this tenant."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can manage phone numbers")

    from app.services.calling_service import CallingService
    from app.services.phone_number_claim import PhoneNumberTakenError

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    svc = CallingService(tenant)
    try:
        result = svc.claim_phone_number(
            str(current_user.tenant_id),
            db,
            phone_number=request.phone_number,
            phone_number_sid=request.phone_number_sid,
        )
        return {
            "message": "Phone number added to your account",
            "phone_number": result["phone_number"],
            "sid": result["sid"],
        }
    except PhoneNumberTakenError:
        raise HTTPException(status_code=409, detail=_NUMBER_TAKEN_MESSAGE)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to add number: {str(e)}")


@router.post("/detach")
def detach_phone_number(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove the assigned phone number from this tenant (does not delete from Twilio)."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can detach phone numbers")

    from app.services.phone_number_inventory import PhoneNumberInventoryService

    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    inventory = PhoneNumberInventoryService(db)
    try:
        result = inventory.detach_from_tenant(tenant.id)
        return {"message": result["message"], **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to detach number: {e}")


@router.post("/change")
def change_phone_number(
    request: "PhoneNumberChangeRequest",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Request a new phone number (replaces current auto-provisioned number)."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can change phone numbers")
    
    from app.schemas.phone_number import PhoneNumberChangeRequest
    from app.services.phone_number_inventory import PhoneNumberInventoryService
    
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Release old number if exists
    inventory = PhoneNumberInventoryService(db)
    if tenant.auto_provisioned_phone_number_id:
        inventory.release_from_tenant(tenant.id, grace_period_days=0)  # Immediate release
    
    # Assign new number
    try:
        phone_number = inventory.assign_to_tenant(
            tenant.id,
            region=request.region,
        )
        return {
            "message": "Phone number changed successfully",
            "phone_number": phone_number.phone_number,
            "status": "active",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to change number: {str(e)}")


# Import here to avoid circular dependency
from app.schemas.phone_number import PhoneNumberChangeRequest
