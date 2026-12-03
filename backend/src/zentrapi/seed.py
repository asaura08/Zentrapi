from __future__ import annotations

import hashlib
import sys
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, col, select

from .config import get_settings
from .database import create_database_engine
from .domain import Role, SubscriptionStatus
from .models import (
    AuditEvent,
    BillingAccount,
    DeviceActivation,
    License,
    Membership,
    Organization,
    Plan,
    Product,
    Subscription,
    User,
)
from .security import b64url, hash_device_key, hash_password, hash_token


def seed() -> None:
    settings = get_settings()
    if not settings.bootstrap_admin_password:
        raise RuntimeError("ZENTRAPI_BOOTSTRAP_ADMIN_PASSWORD is required to seed the database")
    engine = create_database_engine(settings.database_url)
    with Session(engine) as session:
        user = session.exec(
            select(User).where(col(User.email) == settings.bootstrap_admin_email.lower())
        ).one_or_none()
        if user is None:
            user = User(
                email=settings.bootstrap_admin_email.lower(),
                password_hash=hash_password(settings.bootstrap_admin_password),
                is_platform_admin=True,
            )
            session.add(user)
            session.flush()

        organization = session.exec(
            select(Organization).where(
                col(Organization.slug) == settings.bootstrap_organization_slug
            )
        ).one_or_none()
        if organization is None:
            organization = Organization(
                slug=settings.bootstrap_organization_slug,
                name=settings.bootstrap_organization_name,
            )
            session.add(organization)
            session.flush()

        membership = session.exec(
            select(Membership).where(
                col(Membership.organization_id) == organization.id,
                col(Membership.user_id) == user.id,
            )
        ).one_or_none()
        if membership is None:
            session.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role=Role.TENANT_ADMIN,
                )
            )

        for email, role in (
            ("licensing@northstar.example", Role.LICENSE_MANAGER),
            ("audit@northstar.example", Role.AUDITOR),
            ("viewer@northstar.example", Role.VIEWER),
        ):
            member_user = session.exec(select(User).where(col(User.email) == email)).one_or_none()
            if member_user is None:
                member_user = User(
                    email=email,
                    password_hash=hash_password(settings.bootstrap_admin_password),
                )
                session.add(member_user)
                session.flush()
            member = session.exec(
                select(Membership).where(
                    col(Membership.organization_id) == organization.id,
                    col(Membership.user_id) == member_user.id,
                )
            ).one_or_none()
            if member is None:
                session.add(
                    Membership(
                        organization_id=organization.id,
                        user_id=member_user.id,
                        role=role,
                    )
                )

        laboratory = session.exec(
            select(Organization).where(col(Organization.slug) == "northstar-labs")
        ).one_or_none()
        if laboratory is None:
            laboratory = Organization(slug="northstar-labs", name="Northstar Labs")
            session.add(laboratory)
            session.flush()
        laboratory_membership = session.exec(
            select(Membership).where(
                col(Membership.organization_id) == laboratory.id,
                col(Membership.user_id) == user.id,
            )
        ).one_or_none()
        if laboratory_membership is None:
            session.add(
                Membership(
                    organization_id=laboratory.id,
                    user_id=user.id,
                    role=Role.TENANT_ADMIN,
                )
            )

        product = session.exec(
            select(Product).where(col(Product.slug) == "desktop-client")
        ).one_or_none()
        if product is None:
            product = Product(
                slug="desktop-client",
                name="Desktop Client",
                audience="desktop",
            )
            session.add(product)
            session.flush()
        plan = session.exec(
            select(Plan).where(
                col(Plan.product_id) == product.id,
                col(Plan.slug) == "professional",
            )
        ).one_or_none()
        if plan is None:
            plan = Plan(
                product_id=product.id,
                slug="professional",
                name="Professional",
                max_devices=3,
                entitlements={"updates": True, "support": "standard"},
            )
            session.add(plan)
            session.flush()

        enterprise = session.exec(
            select(Plan).where(
                col(Plan.product_id) == product.id,
                col(Plan.slug) == "enterprise",
            )
        ).one_or_none()
        if enterprise is None:
            enterprise = Plan(
                product_id=product.id,
                slug="enterprise",
                name="Enterprise",
                max_devices=10,
                entitlements={
                    "updates": True,
                    "support": "priority",
                    "offline_days": 30,
                },
            )
            session.add(enterprise)
            session.flush()

        api_product = session.exec(
            select(Product).where(col(Product.slug) == "api-toolkit")
        ).one_or_none()
        if api_product is None:
            api_product = Product(
                slug="api-toolkit",
                name="API Toolkit",
                audience="server",
            )
            session.add(api_product)
            session.flush()
        api_plan = session.exec(
            select(Plan).where(
                col(Plan.product_id) == api_product.id,
                col(Plan.slug) == "team",
            )
        ).one_or_none()
        if api_plan is None:
            api_plan = Plan(
                product_id=api_product.id,
                slug="team",
                name="Team",
                max_devices=5,
                entitlements={"requests_per_month": 100_000, "support": "standard"},
            )
            session.add(api_plan)
            session.flush()

        if settings.billing_provider == "fixture":
            billing_account = session.exec(
                select(BillingAccount).where(col(BillingAccount.organization_id) == organization.id)
            ).one_or_none()
            if billing_account is None:
                billing_account = BillingAccount(
                    organization_id=organization.id,
                    provider="fixture",
                    customer_id=f"fixture_customer_{organization.id.hex}",
                )
                session.add(billing_account)
            subscription = session.exec(
                select(Subscription).where(
                    col(Subscription.organization_id) == organization.id,
                    col(Subscription.provider_subscription_id) == "fixture_northstar_business",
                )
            ).one_or_none()
            if subscription is None:
                now = datetime.now(UTC)
                session.add(
                    Subscription(
                        organization_id=organization.id,
                        plan_id=enterprise.id,
                        provider="fixture",
                        provider_subscription_id="fixture_northstar_business",
                        status=SubscriptionStatus.ACTIVE,
                        current_period_start=now - timedelta(days=14),
                        current_period_end=now + timedelta(days=16),
                        latest_event_created=now - timedelta(minutes=30),
                    )
                )

        license_specs = (
            ("Engineering workstations", product, enterprise, 10, 4),
            ("Incident response lab", product, plan, 3, 2),
            ("Automation services", api_product, api_plan, 5, 1),
        )
        for label, licensed_product, licensed_plan, max_devices, device_count in license_specs:
            license_row = session.exec(
                select(License).where(
                    col(License.organization_id) == organization.id,
                    col(License.label) == label,
                )
            ).one_or_none()
            if license_row is None:
                license_row = License(
                    organization_id=organization.id,
                    product_id=licensed_product.id,
                    plan_id=licensed_plan.id,
                    label=label,
                    activation_secret_hash=hash_token(f"northstar-demo:{label}"),
                    max_devices=max_devices,
                )
                session.add(license_row)
                session.flush()
            for index in range(device_count):
                public_key = hashlib.sha256(f"{label}:{index}".encode()).digest()
                device_key_hash = hash_device_key(public_key)
                activation = session.exec(
                    select(DeviceActivation).where(
                        col(DeviceActivation.license_id) == license_row.id,
                        col(DeviceActivation.device_key_hash) == device_key_hash,
                    )
                ).one_or_none()
                if activation is None:
                    session.add(
                        DeviceActivation(
                            license_id=license_row.id,
                            device_key_hash=device_key_hash,
                            device_public_key=b64url(public_key),
                            label=f"Demo device {index + 1}",
                        )
                    )

        seeded_event = session.exec(
            select(AuditEvent).where(
                col(AuditEvent.organization_id) == organization.id,
                col(AuditEvent.action) == "demo.seeded",
            )
        ).one_or_none()
        if seeded_event is None:
            now = datetime.now(UTC)
            session.add_all(
                [
                    AuditEvent(
                        organization_id=organization.id,
                        actor_user_id=user.id,
                        action="demo.seeded",
                        resource_type="organization",
                        resource_id=str(organization.id),
                        details={"dataset": "northstar"},
                        created_at=now - timedelta(minutes=45),
                    ),
                    AuditEvent(
                        organization_id=organization.id,
                        actor_user_id=user.id,
                        action="license.created",
                        resource_type="license",
                        details={"source": "manual"},
                        created_at=now - timedelta(minutes=12),
                    ),
                ]
            )
        session.commit()
    engine.dispose()


def main() -> None:
    seed()
    sys.stdout.write("Database seed completed\n")


if __name__ == "__main__":
    main()
