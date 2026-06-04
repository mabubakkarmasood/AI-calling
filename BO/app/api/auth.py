import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.auth import (
    RegisterRequest, LoginRequest, TokenResponse, UserResponse,
    SendVerificationCodeRequest, VerifyCodeRequest, CompleteRegistrationRequest
)
from app.utils.auth_utils import (
    hash_password, verify_password, create_access_token, create_refresh_token,
    decode_refresh_token, get_current_user,
)
from app.utils.full_platform import user_has_full_platform_access
from app.services.email_service import EmailService

logger = logging.getLogger(__name__)
router = APIRouter()


def _normalize_email(email: str | None) -> str:
    """Single canonical form for auth + verification (Pydantic EmailStr is usually lower; DB must match)."""
    return (email or "").strip().lower()


@router.post("/send-verification-code")
def send_verification_code(request: SendVerificationCodeRequest, db: Session = Depends(get_db)):
    """Send verification code to email (for registration or login)."""
    email_service = EmailService(db)
    em = _normalize_email(request.email)
    code, expires_at = email_service.send_verification_code(em)

    return {
        "message": "Verification code sent to your email",
        "expires_at": expires_at.isoformat()
    }


@router.post("/verify-code")
def verify_code(request: VerifyCodeRequest, db: Session = Depends(get_db)):
    """Verify the email verification code."""
    email_service = EmailService(db)
    em = _normalize_email(request.email)
    is_valid = email_service.verify_code(em, request.code)
    
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code"
        )
    
    # Also update User.email_verified for existing users (e.g. login flow)
    user = db.query(User).filter(func.lower(User.email) == em).first()
    if user:
        user.email_verified = True
        db.commit()
    
    return {
        "message": "Email verified successfully",
        "verified": True
    }


@router.post("/register", response_model=dict, status_code=status.HTTP_201_CREATED)
def register(request: RegisterRequest, db: Session = Depends(get_db)):
    """
    Step 1: Register with email/password.
    Sends verification code. User must verify before completing registration.
    """
    email_norm = _normalize_email(request.email)
    # Case-insensitive duplicate check (login uses lower(); storage must be consistent)
    existing = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Send verification code
    email_service = EmailService(db)
    code, expires_at = email_service.send_verification_code(email_norm)
    
    # Store registration data temporarily (in production, use Redis or session)
    # For now, we'll require user to verify code first, then complete registration
    # In a real app, you might store this in Redis with a session key
    
    return {
        "message": "Verification code sent to your email. Please verify to continue.",
        "email": email_norm,
        "expires_at": expires_at.isoformat()
    }


@router.post("/complete-registration", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def complete_registration(request: CompleteRegistrationRequest, db: Session = Depends(get_db)):
    """
    Step 2: Complete registration after email verification and plan selection.
    Creates user and tenant, returns auth token.
    """
    email_norm = _normalize_email(request.email)
    # Check if email already exists (case-insensitive)
    existing = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Verify that email was verified (check latest verification record)
    from app.models.email_verification import EmailVerification
    verification = (
        db.query(EmailVerification)
        .filter(
            func.lower(EmailVerification.email) == email_norm,
            EmailVerification.verified == True,
        )
        .order_by(EmailVerification.verified_at.desc())
        .first()
    )
    
    if not verification:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email not verified. Please verify your email first.",
        )
    
    # Check if verification was recent (within last hour)
    from datetime import datetime, timedelta
    if verification.verified_at < datetime.utcnow() - timedelta(hours=1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification expired. Please verify your email again.",
        )
    
    def _s(v: Optional[str], mx: int) -> Optional[str]:
        if v is None:
            return None
        t = v.strip()
        if not t:
            return None
        return t[:mx]

    cc = (_s(request.billing_address_country, 2) or "").upper()
    if cc and len(cc) != 2:
        cc = cc[:2]

    # Create tenant
    tenant = Tenant(
        name=request.company_name,
        company_description=request.company_description,
        agent_name=request.agent_name or None,
        subscription_plan=request.subscription_plan,
        contact_phone=_s(request.contact_phone, 50),
        billing_address_line1=_s(request.billing_address_line1, 500),
        billing_address_city=_s(request.billing_address_city, 120),
        billing_address_state=_s(request.billing_address_state, 120),
        billing_address_postal_code=_s(request.billing_address_postal_code, 32),
        billing_address_country=cc or None,
    )
    db.add(tenant)
    db.flush()
    from app.services.plan_snapshot import apply_subscription_snapshot
    apply_subscription_snapshot(db, tenant, request.subscription_plan)

    # Create user
    user = User(
        tenant_id=tenant.id,
        email=email_norm,
        password_hash=hash_password(request.password),
        full_name=request.full_name,
        role="admin",
        email_verified=True  # Mark as verified since we checked above
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    
    # Auto-provision phone number for paid plans
    if request.subscription_plan != "free":
        try:
            from app.services.phone_number_inventory import PhoneNumberInventoryService
            inventory = PhoneNumberInventoryService(db)
            phone_number = inventory.assign_to_tenant(tenant.id)
            logger.info(f"Auto-provisioned phone number {phone_number.phone_number} for tenant {tenant.id}")
        except Exception as e:
            logger.error(f"Failed to auto-provision phone number: {e}")
            tenant.phone_number_status = "pending"
            db.commit()
    
    token_data = {"sub": str(user.id), "tenant_id": str(user.tenant_id)}
    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data=token_data)

    user_resp = UserResponse.model_validate(user)
    user_resp.subscription_plan = tenant.subscription_plan or "free"
    user_resp = user_resp.model_copy(
        update={"full_platform_access": user_has_full_platform_access(user)}
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user_resp,
        requires_plan_selection=(user_resp.subscription_plan == "free")
        and not user_resp.full_platform_access,
    )


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate user and return JWT token."""
    email_norm = (request.email or "").strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email_norm).first()
    pwd = (request.password or "").strip()
    try:
        pwd_ok = user and verify_password(pwd, user.password_hash)
    except (ValueError, TypeError):
        pwd_ok = False
    if not pwd_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated",
        )

    if not user.email_verified:
        email_service = EmailService(db)
        email_service.send_verification_code(email_norm)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Verification code sent to your email.",
        )

    tenant = user.tenant
    sub_plan = tenant.subscription_plan or "free" if tenant else "free"
    if tenant:
        try:
            from app.services.stripe_tenant_sync import maybe_reconcile_missed_checkout_completion

            if maybe_reconcile_missed_checkout_completion(db, tenant):
                db.refresh(tenant)
                sub_plan = tenant.subscription_plan or "free"
        except Exception as ex:
            logger.warning("POST /auth/login: Stripe reconcile skipped: %s", ex)

    token_data = {"sub": str(user.id), "tenant_id": str(user.tenant_id)}
    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data=token_data)

    user_resp = UserResponse.model_validate(user)
    user_resp.subscription_plan = sub_plan
    user_resp = user_resp.model_copy(
        update={"full_platform_access": user_has_full_platform_access(user)}
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user_resp,
        requires_plan_selection=(user_resp.subscription_plan == "free")
        and not user_resp.full_platform_access,
    )


@router.post("/refresh")
def refresh_token(request: Request, db: Session = Depends(get_db)):
    """Exchange a valid refresh token for a new access + refresh token pair."""
    import json
    try:
        body = json.loads(request._body) if hasattr(request, '_body') else {}
    except Exception:
        body = {}

    # Accept refresh_token from body or Authorization header
    rt = body.get("refresh_token", "")
    if not rt:
        auth = request.headers.get("authorization", "")
        if auth.startswith("Bearer "):
            rt = auth[7:]
    if not rt:
        raise HTTPException(status_code=400, detail="refresh_token is required")

    payload = decode_refresh_token(rt)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    token_data = {"sub": str(user.id), "tenant_id": str(user.tenant_id)}
    return {
        "access_token": create_access_token(data=token_data),
        "refresh_token": create_refresh_token(data=token_data),
        "token_type": "bearer",
    }


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get current authenticated user."""
    sub_plan = "free"
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if tenant:
        sub_plan = tenant.subscription_plan or "free"
        try:
            from app.services.stripe_tenant_sync import maybe_reconcile_missed_checkout_completion

            if maybe_reconcile_missed_checkout_completion(db, tenant):
                db.refresh(tenant)
                sub_plan = tenant.subscription_plan or "free"
        except Exception as ex:
            logger.warning("GET /auth/me: Stripe reconcile skipped: %s", ex)

    resp = UserResponse.model_validate(current_user)
    return resp.model_copy(
        update={
            "full_platform_access": user_has_full_platform_access(current_user),
            "subscription_plan": sub_plan,
        }
    )


@router.delete("/me")
def delete_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete the current user's account and all associated data (tenant, leads, campaigns, etc.)."""
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Delete tenant (cascade will delete users, leads, campaigns, calls, etc.)
    db.delete(tenant)
    db.commit()
    
    logger.info(f"Account deleted for user {current_user.id}, tenant {tenant.id}")
    
    return {"message": "Account deleted successfully"}
