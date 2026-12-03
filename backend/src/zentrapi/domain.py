from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    TENANT_ADMIN = "tenant_admin"
    LICENSE_MANAGER = "license_manager"
    AUDITOR = "auditor"
    VIEWER = "viewer"


class Permission(StrEnum):
    ORGANIZATION_READ = "organization:read"
    MEMBER_READ = "member:read"
    MEMBER_MANAGE = "member:manage"
    CATALOG_READ = "catalog:read"
    LICENSE_READ = "license:read"
    LICENSE_MANAGE = "license:manage"
    ACTIVATION_READ = "activation:read"
    ACTIVATION_MANAGE = "activation:manage"
    BILLING_READ = "billing:read"
    BILLING_MANAGE = "billing:manage"
    AUDIT_READ = "audit:read"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.TENANT_ADMIN: frozenset(Permission),
    Role.LICENSE_MANAGER: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.MEMBER_READ,
            Permission.CATALOG_READ,
            Permission.LICENSE_READ,
            Permission.LICENSE_MANAGE,
            Permission.ACTIVATION_READ,
            Permission.ACTIVATION_MANAGE,
        }
    ),
    Role.AUDITOR: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.MEMBER_READ,
            Permission.CATALOG_READ,
            Permission.LICENSE_READ,
            Permission.ACTIVATION_READ,
            Permission.BILLING_READ,
            Permission.AUDIT_READ,
        }
    ),
    Role.VIEWER: frozenset(
        {
            Permission.ORGANIZATION_READ,
            Permission.CATALOG_READ,
            Permission.LICENSE_READ,
        }
    ),
}


class AccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class LicenseStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


class ActivationStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"


class SubscriptionStatus(StrEnum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    UNPAID = "unpaid"
    CANCELED = "canceled"
    INCOMPLETE_EXPIRED = "incomplete_expired"


class ProcessingStatus(StrEnum):
    RECEIVED = "received"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ChallengePurpose(StrEnum):
    ACTIVATE = "activate"
    REFRESH = "refresh"
    DEACTIVATE = "deactivate"
