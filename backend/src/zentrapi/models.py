from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, Column, DateTime, Enum, Index, String, UniqueConstraint
from sqlmodel import Field, SQLModel

from .domain import (
    AccountStatus,
    ActivationStatus,
    LicenseStatus,
    ProcessingStatus,
    Role,
    SubscriptionStatus,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def enum_column(enum_type: type[Any]) -> Column[Any]:
    return Column(Enum(enum_type, native_enum=False), nullable=False)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    email: str = Field(sa_column=Column(String(320), unique=True, index=True, nullable=False))
    password_hash: str = Field(max_length=512)
    is_active: bool = True
    is_platform_admin: bool = False
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Organization(SQLModel, table=True):
    __tablename__ = "organizations"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    slug: str = Field(sa_column=Column(String(80), unique=True, index=True, nullable=False))
    name: str = Field(max_length=160)
    status: AccountStatus = Field(
        default=AccountStatus.ACTIVE,
        sa_column=enum_column(AccountStatus),
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Membership(SQLModel, table=True):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True)
    user_id: UUID = Field(foreign_key="users.id", index=True)
    role: Role = Field(sa_column=enum_column(Role))
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Product(SQLModel, table=True):
    __tablename__ = "products"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    slug: str = Field(sa_column=Column(String(80), unique=True, index=True, nullable=False))
    name: str = Field(max_length=160)
    audience: str = Field(default="desktop", max_length=120)
    is_active: bool = True


class Plan(SQLModel, table=True):
    __tablename__ = "plans"
    __table_args__ = (UniqueConstraint("product_id", "slug"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    product_id: UUID = Field(foreign_key="products.id", index=True)
    slug: str = Field(max_length=80)
    name: str = Field(max_length=160)
    stripe_price_id: str | None = Field(default=None, max_length=255, unique=True)
    entitlements: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False)
    )
    max_devices: int = Field(default=1, ge=1, le=10_000)
    is_active: bool = True


class BillingAccount(SQLModel, table=True):
    __tablename__ = "billing_accounts"
    __table_args__ = (UniqueConstraint("provider", "customer_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", unique=True, index=True)
    provider: str = Field(max_length=40)
    customer_id: str = Field(max_length=255, index=True)
    pending_checkout_id: str | None = Field(default=None, max_length=255, unique=True)
    pending_checkout_url: str | None = Field(default=None, max_length=2048)
    pending_checkout_plan_id: UUID | None = None
    pending_checkout_key_hash: str | None = Field(default=None, max_length=64)
    pending_checkout_created_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class Subscription(SQLModel, table=True):
    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("provider", "provider_subscription_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True)
    plan_id: UUID = Field(foreign_key="plans.id", index=True)
    provider: str = Field(max_length=40)
    provider_subscription_id: str = Field(max_length=255, index=True)
    status: SubscriptionStatus = Field(sa_column=enum_column(SubscriptionStatus))
    current_period_start: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    current_period_end: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    latest_event_created: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class License(SQLModel, table=True):
    __tablename__ = "licenses"
    __table_args__ = (Index("ix_licenses_org_status", "organization_id", "status"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True)
    product_id: UUID = Field(foreign_key="products.id", index=True)
    plan_id: UUID | None = Field(default=None, foreign_key="plans.id", index=True)
    subscription_id: UUID | None = Field(default=None, foreign_key="subscriptions.id", index=True)
    label: str = Field(max_length=160)
    activation_secret_hash: str = Field(max_length=64)
    status: LicenseStatus = Field(
        default=LicenseStatus.ACTIVE, sa_column=enum_column(LicenseStatus)
    )
    max_devices: int = Field(default=1, ge=1, le=10_000)
    revision: int = Field(default=1, ge=1)
    expires_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class DeviceActivation(SQLModel, table=True):
    __tablename__ = "device_activations"
    __table_args__ = (UniqueConstraint("license_id", "device_key_hash"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    license_id: UUID = Field(foreign_key="licenses.id", index=True)
    device_key_hash: str = Field(max_length=64)
    device_public_key: str = Field(max_length=128)
    label: str | None = Field(default=None, max_length=160)
    status: ActivationStatus = Field(
        default=ActivationStatus.ACTIVE,
        sa_column=enum_column(ActivationStatus),
    )
    first_seen_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    last_seen_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class WebhookEvent(SQLModel, table=True):
    __tablename__ = "webhook_events"
    __table_args__ = (UniqueConstraint("provider", "external_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    provider: str = Field(max_length=40)
    external_id: str = Field(max_length=255)
    event_type: str = Field(max_length=255)
    payload_hash: str = Field(max_length=64)
    status: ProcessingStatus = Field(
        default=ProcessingStatus.RECEIVED,
        sa_column=enum_column(ProcessingStatus),
    )
    attempts: int = 0
    provider_created_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    processed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    error_code: str | None = Field(default=None, max_length=120)


class RefreshSession(SQLModel, table=True):
    __tablename__ = "refresh_sessions"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    family_id: UUID = Field(default_factory=uuid4, index=True)
    generation: int = 0
    user_id: UUID = Field(foreign_key="users.id", index=True)
    active_organization_id: UUID | None = Field(default=None, foreign_key="organizations.id")
    token_hash: str = Field(max_length=64, unique=True, index=True)
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    used_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    revoked_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class Invitation(SQLModel, table=True):
    __tablename__ = "invitations"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID = Field(foreign_key="organizations.id", index=True)
    email: str = Field(max_length=320, index=True)
    role: Role = Field(sa_column=enum_column(Role))
    token_hash: str = Field(max_length=64, unique=True, index=True)
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    consumed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class PasswordReset(SQLModel, table=True):
    __tablename__ = "password_resets"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID = Field(foreign_key="users.id", index=True)
    token_hash: str = Field(max_length=64, unique=True, index=True)
    expires_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    consumed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )


class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_events"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    organization_id: UUID | None = Field(default=None, foreign_key="organizations.id", index=True)
    actor_user_id: UUID | None = Field(default=None, foreign_key="users.id", index=True)
    action: str = Field(max_length=120, index=True)
    resource_type: str = Field(max_length=120)
    resource_id: str | None = Field(default=None, max_length=120)
    request_id: str | None = Field(default=None, max_length=120)
    outcome: str = Field(default="success", max_length=40)
    details: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(
        default_factory=utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
