from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from .domain import (
    ActivationStatus,
    ChallengePurpose,
    LicenseStatus,
    Role,
    SubscriptionStatus,
)


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](APIModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class UserView(APIModel):
    id: UUID
    email: EmailStr
    is_platform_admin: bool


class OrganizationView(APIModel):
    id: UUID
    slug: str
    name: str
    status: str
    role: Role | None = None


class AuthResponse(APIModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserView
    organizations: list[OrganizationView]
    active_organization_id: UUID | None
    capabilities: list[str]


class LoginRequest(APIModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=1024)


class PasswordForgotRequest(APIModel):
    email: EmailStr


class PasswordForgotResponse(APIModel):
    message: str
    development_token: str | None = None


class PasswordResetRequest(APIModel):
    token: str = Field(min_length=32, max_length=512)
    password: str = Field(min_length=12, max_length=1024)


class InvitationAcceptRequest(APIModel):
    token: str = Field(min_length=32, max_length=512)
    password: str = Field(min_length=12, max_length=1024)


class SwitchOrganizationRequest(APIModel):
    organization_id: UUID


class ProfileUpdate(APIModel):
    email: EmailStr | None = None
    current_password: str | None = Field(default=None, min_length=8, max_length=1024)
    new_password: str | None = Field(default=None, min_length=12, max_length=1024)


class OrganizationCreate(APIModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)


class MemberView(APIModel):
    id: UUID
    user_id: UUID
    email: EmailStr
    role: Role
    status: str = "active"
    created_at: datetime


class InvitationCreate(APIModel):
    email: EmailStr
    role: Role


class InvitationView(APIModel):
    id: UUID
    organization_id: UUID
    email: EmailStr
    role: Role
    expires_at: datetime
    consumed_at: datetime | None


class InvitationCreated(APIModel):
    invitation: InvitationView
    development_token: str | None = None


class MemberRoleUpdate(APIModel):
    role: Role


class ProductCreate(APIModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    audience: str = Field(default="desktop", min_length=1, max_length=120)
    is_active: bool = True


class ProductUpdate(APIModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    audience: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None


class ProductView(APIModel):
    id: UUID
    slug: str
    name: str
    audience: str
    is_active: bool


class PlanCreate(APIModel):
    product_id: UUID
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    stripe_price_id: str | None = Field(default=None, max_length=255)
    entitlements: dict[str, Any] = Field(default_factory=dict)
    max_devices: int = Field(default=1, ge=1, le=10_000)
    is_active: bool = True


class PlanUpdate(APIModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    stripe_price_id: str | None = Field(default=None, max_length=255)
    entitlements: dict[str, Any] | None = None
    max_devices: int | None = Field(default=None, ge=1, le=10_000)
    is_active: bool | None = None


class PlanView(APIModel):
    id: UUID
    product_id: UUID
    slug: str
    name: str
    stripe_price_id: str | None
    entitlements: dict[str, Any]
    max_devices: int
    is_active: bool


class LicenseCreate(APIModel):
    product_id: UUID
    plan_id: UUID | None = None
    label: str = Field(min_length=1, max_length=160)
    max_devices: int | None = Field(default=None, ge=1, le=10_000)
    expires_at: datetime | None = None


class LicenseView(APIModel):
    id: UUID
    organization_id: UUID
    product_id: UUID
    product_name: str
    plan_id: UUID | None
    plan_name: str | None
    subscription_id: UUID | None
    label: str
    status: LicenseStatus
    max_devices: int
    devices_used: int = 0
    revision: int
    expires_at: datetime | None
    created_at: datetime


class LicenseCreated(APIModel):
    license: LicenseView
    activation_credential: str


class DeviceActivationView(APIModel):
    id: UUID
    license_id: UUID
    device_key_hash: str
    label: str | None
    status: ActivationStatus
    first_seen_at: datetime
    last_seen_at: datetime


class ActivationChallengeRequest(APIModel):
    purpose: ChallengePurpose = ChallengePurpose.ACTIVATE
    activation_credential: str | None = None
    activation_id: UUID | None = None
    device_public_key: str = Field(min_length=43, max_length=128)


class ActivationChallengeResponse(APIModel):
    challenge_id: str
    nonce: str
    message: str
    expires_in: int


class ActivationCompleteRequest(APIModel):
    challenge_id: str = Field(min_length=16, max_length=200)
    signature: str = Field(min_length=80, max_length=128)
    device_label: str | None = Field(default=None, max_length=160)


class ActivationCompleteResponse(APIModel):
    activation_id: UUID
    license_id: UUID
    entitlement: str | None = None
    entitlement_expires_in: int | None = None
    deactivated: bool = False


class CheckoutRequest(APIModel):
    plan_id: UUID
    success_url: str
    cancel_url: str


class CheckoutResponse(APIModel):
    provider: str
    checkout_url: str | None = None
    checkout_session_id: str


class PortalRequest(APIModel):
    return_url: str


class PortalResponse(APIModel):
    provider: str
    portal_url: str | None = None
    portal_session_id: str


class SubscriptionView(APIModel):
    id: UUID
    plan_id: UUID
    status: SubscriptionStatus
    current_period_start: datetime | None
    current_period_end: datetime | None


class AuditEventView(APIModel):
    id: UUID
    organization_id: UUID | None
    actor_user_id: UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    details: dict[str, Any]
    created_at: datetime


class OverviewResponse(APIModel):
    organizations: int
    members: int
    active_licenses: int
    device_slots_used: int
    device_slots_total: int
    subscription_status: SubscriptionStatus | None
    recent_audit_events: list[AuditEventView]


class MessageResponse(APIModel):
    message: str


class HealthResponse(APIModel):
    status: str
    database: str | None = None
    redis: str | None = None
