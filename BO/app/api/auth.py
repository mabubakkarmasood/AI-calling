import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.auth import (
    RegisterRequest, LoginRequest, TokenResponse, UserResponse,
    SendVerificationCodeRequest, VerifyCodeRequest, CompleteRegistrationRequest
)
from app.utils.auth_utils import hash_password, verify_password, create_access_token, get_current_user
from app.services.email_service import EmailService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/send-verification-code")
def send_verification_code(request: SendVerificationCodeRequest, db: Session = Depends(get_db)):
    """Send verification code to email (for registration or login)."""
    email_service = EmailService(db)
    code, expires_at = email_service.send_verification_code(request.email)
    
    return {
        "message": "Verification code sent to your email",
        "expires_at": expires_at.isoformat()
    }


@router.post("/verify-code")
def verify_code(request: VerifyCodeRequest, db: Session = Depends(get_db)):
    """Verify the email verification code."""
    email_service = EmailService(db)
    is_valid = email_service.verify_code(request.email, request.code)
    
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification code"
        )
    
    # Also update User.email_verified for existing users (e.g. login flow)
    user = db.query(User).filter(User.email == request.email).first()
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
    # Check if email already exists
    existing = db.query(User).filter(User.email == request.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    
    # Send verification code
    email_service = EmailService(db)
    code, expires_at = email_service.send_verification_code(request.email)
    
    # Store registration data temporarily (in production, use Redis or session)
    # For now, we'll require user to verify code first, then complete registration
    # In a real app, you might store this in Redis with a session key
    
    return {
        "message": "Verification code sent to your email. Please verify to continue.",
        "email": request.email,
        "expires_at": expires_at.isoformat()
    }


@router.post("/complete-registration", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def complete_registration(request: CompleteRegistrationRequest, db: Session = Depends(get_db)):
    """
    Step 2: Complete registration after email verification and plan selection.
    Creates user and tenant, returns auth token.
    """
    # Check if email already exists
    existing = db.query(User).filter(User.email == request.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    
    # Verify that email was verified (check latest verification record)
    from app.models.email_verification import EmailVerification
    verification = db.query(EmailVerification).filter(
        EmailVerification.email == request.email,
        EmailVerification.verified == True
    ).order_by(EmailVerification.verified_at.desc()).first()
    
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
    
    # Create tenant
    tenant = Tenant(
        name=request.company_name,
        company_description=request.company_description,
        agent_name=request.agent_name or None,
        subscription_plan=request.subscription_plan
    )
    db.add(tenant)
    db.flush()
    from app.services.plan_snapshot import apply_subscription_snapshot
    apply_subscription_snapshot(db, tenant, request.subscription_plan)

    # Create user
    user = User(
        tenant_id=tenant.id,
        email=request.email,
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
    
    # Generate token
    access_token = create_access_token(data={"sub": str(user.id), "tenant_id": str(user.tenant_id)})
    
    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
        requires_plan_selection=False
    )


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate user and return JWT token."""
    email_norm = (request.email or "").strip().lower()
    # Case-insensitive match (legacy rows); prefer normalized storage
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
    
    # Check if email is verified
    if not user.email_verified:
        # Send verification code
        email_service = EmailService(db)
        email_service.send_verification_code(email_norm)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Verification code sent to your email.",
        )
    
    access_token = create_access_token(data={"sub": str(user.id), "tenant_id": str(user.tenant_id)})
    
    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
        requires_plan_selection=False
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Get current authenticated user."""
    return UserResponse.model_validate(current_user)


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
