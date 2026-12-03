from __future__ import annotations

from uuid import uuid4

import pytest
from sqlmodel import Session, select

from zentrapi.domain import LicenseStatus, Role
from zentrapi.models import AuditEvent, License, Membership, Organization, User
from zentrapi.security import hash_password, hash_token

from .conftest import AppContext, authorization, login


async def authenticated_headers(context: AppContext) -> dict[str, str]:
    payload = await login(context)
    return authorization(str(payload["access_token"]))


@pytest.mark.asyncio
async def test_platform_organization_and_catalog_management(context: AppContext) -> None:
    headers = await authenticated_headers(context)

    organizations = await context.client.get("/api/v1/organizations", headers=headers)
    assert organizations.status_code == 200
    assert organizations.json()["items"][0]["role"] == "tenant_admin"
    current = await context.client.get("/api/v1/organizations/current", headers=headers)
    assert current.status_code == 200
    assert current.json()["slug"] == "acme"
    platform = await context.client.get("/api/v1/platform/organizations", headers=headers)
    assert platform.status_code == 200

    created_org = await context.client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"slug": "northwind", "name": "Northwind"},
    )
    assert created_org.status_code == 201
    duplicate_org = await context.client.post(
        "/api/v1/organizations",
        headers=headers,
        json={"slug": "northwind", "name": "Northwind duplicate"},
    )
    assert duplicate_org.status_code == 409

    products = await context.client.get(
        "/api/v1/products?search=desktop&active=true", headers=headers
    )
    assert products.status_code == 200
    assert products.json()["total"] == 1
    created_product = await context.client.post(
        "/api/v1/products",
        headers=headers,
        json={"slug": "agent", "name": "Agent", "audience": "server"},
    )
    assert created_product.status_code == 201
    product_id = created_product.json()["id"]
    duplicate_product = await context.client.post(
        "/api/v1/products",
        headers=headers,
        json={"slug": "agent", "name": "Duplicate", "audience": "server"},
    )
    assert duplicate_product.status_code == 409
    updated_product = await context.client.patch(
        f"/api/v1/products/{product_id}",
        headers=headers,
        json={"name": "Agent Runtime", "is_active": False},
    )
    assert updated_product.status_code == 200
    assert updated_product.json()["name"] == "Agent Runtime"
    missing_product = await context.client.patch(
        f"/api/v1/products/{uuid4()}", headers=headers, json={"name": "Missing"}
    )
    assert missing_product.status_code == 404

    invalid_plan = await context.client.post(
        "/api/v1/plans",
        headers=headers,
        json={
            "product_id": str(uuid4()),
            "slug": "starter",
            "name": "Starter",
            "max_devices": 1,
        },
    )
    assert invalid_plan.status_code == 404
    created_plan = await context.client.post(
        "/api/v1/plans",
        headers=headers,
        json={
            "product_id": product_id,
            "slug": "starter",
            "name": "Starter",
            "max_devices": 2,
            "entitlements": {"sync": True},
        },
    )
    assert created_plan.status_code == 201
    plan_id = created_plan.json()["id"]
    duplicate_plan = await context.client.post(
        "/api/v1/plans",
        headers=headers,
        json={
            "product_id": product_id,
            "slug": "starter",
            "name": "Starter duplicate",
            "max_devices": 1,
        },
    )
    assert duplicate_plan.status_code == 409
    plans = await context.client.get(
        f"/api/v1/plans?product_id={product_id}&search=Starter", headers=headers
    )
    assert plans.status_code == 200
    assert plans.json()["total"] == 1
    updated_plan = await context.client.patch(
        f"/api/v1/plans/{plan_id}", headers=headers, json={"name": "Starter Plus"}
    )
    assert updated_plan.status_code == 200
    assert updated_plan.json()["name"] == "Starter Plus"
    missing_plan = await context.client.patch(
        f"/api/v1/plans/{uuid4()}", headers=headers, json={"name": "Missing"}
    )
    assert missing_plan.status_code == 404


@pytest.mark.asyncio
async def test_member_profile_overview_audit_and_health_routes(context: AppContext) -> None:
    headers = await authenticated_headers(context)
    with Session(context.engine) as session:
        colleague = User(
            email="colleague@zentrapi.example",
            password_hash=hash_password("another correct horse battery staple"),
        )
        session.add(colleague)
        session.flush()
        membership = Membership(
            organization_id=context.organization.id,
            user_id=colleague.id,
            role=Role.LICENSE_MANAGER,
        )
        session.add(membership)
        session.commit()
        session.refresh(membership)
        membership_id = membership.id

    members = await context.client.get("/api/v1/members?search=colleague", headers=headers)
    assert members.status_code == 200
    assert members.json()["total"] == 1
    updated = await context.client.patch(
        f"/api/v1/members/{membership_id}", headers=headers, json={"role": "auditor"}
    )
    assert updated.status_code == 200
    assert updated.json()["role"] == "auditor"
    removed = await context.client.delete(f"/api/v1/members/{membership_id}", headers=headers)
    assert removed.status_code == 200
    missing = await context.client.delete(f"/api/v1/members/{uuid4()}", headers=headers)
    assert missing.status_code == 404

    with Session(context.engine) as session:
        own_membership = session.exec(
            select(Membership).where(Membership.user_id == context.user.id)
        ).one()
        own_membership_id = own_membership.id
    demote_last_admin = await context.client.patch(
        f"/api/v1/members/{own_membership_id}",
        headers=headers,
        json={"role": "viewer"},
    )
    assert demote_last_admin.status_code == 409
    remove_last_admin = await context.client.delete(
        f"/api/v1/members/{own_membership_id}", headers=headers
    )
    assert remove_last_admin.status_code == 409

    invitation = await context.client.post(
        "/api/v1/members/invitations",
        headers=headers,
        json={"email": "invitee@zentrapi.example", "role": "viewer"},
    )
    assert invitation.status_code == 201
    assert invitation.json()["development_token"]
    pending = await context.client.post(
        "/api/v1/members/invitations",
        headers=headers,
        json={"email": "invitee@zentrapi.example", "role": "viewer"},
    )
    assert pending.status_code == 409

    profile = await context.client.get("/api/v1/profile", headers=headers)
    assert profile.status_code == 200
    unchanged = await context.client.patch("/api/v1/profile", headers=headers, json={})
    assert unchanged.status_code == 200
    bad_password = await context.client.patch(
        "/api/v1/profile",
        headers=headers,
        json={"email": "new-owner@zentrapi.example", "current_password": "incorrect value"},
    )
    assert bad_password.status_code == 400
    outstanding_reset = await context.client.post(
        "/api/v1/auth/password/forgot", json={"email": context.user.email}
    )
    outstanding_reset_token = outstanding_reset.json()["development_token"]
    assert outstanding_reset_token
    changed = await context.client.patch(
        "/api/v1/profile",
        headers=headers,
        json={
            "email": "new-owner@zentrapi.example",
            "current_password": context.password,
            "new_password": "new correct horse battery staple",
        },
    )
    assert changed.status_code == 200
    assert changed.json()["email"] == "new-owner@zentrapi.example"
    invalidated_reset = await context.client.post(
        "/api/v1/auth/password/reset",
        json={
            "token": outstanding_reset_token,
            "password": "stale reset should not work",
        },
    )
    assert invalidated_reset.status_code == 400

    signed_in_again = await context.client.post(
        "/api/v1/auth/login",
        json={
            "email": "new-owner@zentrapi.example",
            "password": "new correct horse battery staple",
        },
    )
    assert signed_in_again.status_code == 200
    headers = authorization(signed_in_again.json()["access_token"])

    overview = await context.client.get("/api/v1/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["members"] == 1
    audit = await context.client.get("/api/v1/audit?action=profile.updated", headers=headers)
    assert audit.status_code == 200
    assert audit.json()["total"] == 1
    keys = await context.client.get("/api/v1/.well-known/entitlement-jwks.json")
    assert keys.status_code == 200
    assert keys.json()["keys"][0]["crv"] == "Ed25519"
    assert (await context.client.get("/health/live")).status_code == 200
    ready = await context.client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"


@pytest.mark.asyncio
async def test_role_boundaries_and_cross_tenant_license_lookup(context: AppContext) -> None:
    viewer_password = "viewer correct horse battery staple"
    with Session(context.engine) as session:
        viewer = User(
            email="viewer@zentrapi.example",
            password_hash=hash_password(viewer_password),
        )
        other_org = Organization(slug="other", name="Other")
        session.add(viewer)
        session.add(other_org)
        session.flush()
        session.add(
            Membership(
                organization_id=context.organization.id,
                user_id=viewer.id,
                role=Role.VIEWER,
            )
        )
        session.add(
            AuditEvent(
                organization_id=context.organization.id,
                action="license.secret_internal_event",
                resource_type="license",
                resource_id="internal-resource-id",
                details={"source": "restricted"},
            )
        )
        foreign_license = License(
            organization_id=other_org.id,
            product_id=context.product.id,
            plan_id=context.plan.id,
            label="Foreign",
            activation_secret_hash=hash_token("foreign-secret"),
            status=LicenseStatus.ACTIVE,
        )
        session.add(foreign_license)
        session.commit()
        session.refresh(foreign_license)
        foreign_license_id = foreign_license.id

    signed_in = await context.client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@zentrapi.example", "password": viewer_password},
    )
    assert signed_in.status_code == 200
    viewer_headers = authorization(signed_in.json()["access_token"])
    assert signed_in.json()["capabilities"] == [
        "catalog:read",
        "license:read",
        "organization:read",
    ]
    assert (await context.client.get("/api/v1/products", headers=viewer_headers)).status_code == 200
    assert (await context.client.get("/api/v1/members", headers=viewer_headers)).status_code == 403
    viewer_overview = await context.client.get("/api/v1/overview", headers=viewer_headers)
    assert viewer_overview.status_code == 200
    assert viewer_overview.json()["recent_audit_events"] == []
    assert (
        await context.client.post(
            "/api/v1/products",
            headers=viewer_headers,
            json={"slug": "forbidden", "name": "Forbidden"},
        )
    ).status_code == 403
    foreign = await context.client.get(
        f"/api/v1/licenses/{foreign_license_id}", headers=viewer_headers
    )
    assert foreign.status_code == 404
    switch = await context.client.post(
        "/api/v1/auth/switch-organization",
        headers=viewer_headers,
        json={"organization_id": str(uuid4())},
    )
    assert switch.status_code == 403
