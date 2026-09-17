from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional
from uuid import UUID


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len((v or "").strip()) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v

class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class SendVerificationCodeRequest(BaseModel):
    email: EmailStr


class VerifyCodeRequest(BaseModel):
    email: EmailStr
    code: str


class ResetPasswordRequest(BaseModel):
    email: EmailStr
    new_password: str


class CompleteRegistrationRequest(BaseModel):
    """Complete registration after email verification and plan selection."""
    email: EmailStr
    password: str
    full_name: str
    company_name: str
    company_description: Optional[str] = None
    agent_name: Optional[str] = None  # Name AI says when calling: "Hi, this is [agent_name] from [company]"
    subscription_plan: str = "free"
    contact_phone: Optional[str] = None
    billing_address_line1: Optional[str] = None
    billing_address_city: Optional[str] = None
    billing_address_state: Optional[str] = None
    billing_address_postal_code: Optional[str] = None
    billing_address_country: Optional[str] = None  # ISO 3166-1 alpha-2

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v: str) -> str:
        if len((v or "").strip()) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: "UserResponse"
    requires_plan_selection: bool = False


class UserResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    role: str
    tenant_id: UUID
    is_active: bool
    email_verified: bool
    full_platform_access: bool = False
    subscription_plan: str = "free"
    subscription_access_revoked: bool = False
    requires_plan_selection: bool = False

    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None


TokenResponse.model_rebuild()
