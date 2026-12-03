from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlmodel import Session

from zentrapi.domain import Role
from zentrapi.models import Invitation, Membership, Organization, User
from zentrapi.security import hash_password, hash_token, random_token

from .conftest import AppContext, authorization, login


@pytest.mark.asyncio
async def test_transactional_links_keep_tokens_out_of_query_strings(
    context: AppContext,
) -> None:
    delivered: dict[str, str] = {}

    class CapturingSender:
        def send_password_reset(self, recipient: str, reset_url: str) -> None:
            delivered["reset_recipient"] = recipient
            delivered["reset_url"] = reset_url

        def send_invitation(
            self,
            recipient: str,
            organization_name: str,
            role: str,
            invitation_url: str,
        ) -> None:
            delivered["invite_recipient"] = recipient
            delivered["invite_url"] = invitation_url

    context.app.state.email_sender = CapturingSender()
    forgot = await context.client.post(
        "/api/v1/auth/password/forgot", json={"email": context.user.email}
    )
    assert forgot.status_code == 200

    authenticated = await login(context)
    invite = await context.client.post(
        "/api/v1/members/invitations",
        headers=authorization(str(authenticated["access_token"])),
        json={"email": "fragment-link@zentrapi.example", "role": "viewer"},
    )
    assert invite.status_code == 201

    for key in ("reset_url", "invite_url"):
        link = urlsplit(delivered[key])
        assert link.query == ""
        assert len(parse_qs(link.fragment)["token"][0]) >= 32


@pytest.mark.asyncio
async def test_password_reset_is_single_use_and_revokes_sessions(context: AppContext) -> None:
    signed_in = await login(context)
    old_access = str(signed_in["access_token"])
    forgot = await context.client.post(
        "/api/v1/auth/password/forgot", json={"email": context.user.email}
    )
    token = forgot.json()["development_token"]
    assert token
    second_forgot = await context.client.post(
        "/api/v1/auth/password/forgot", json={"email": context.user.email}
    )
    second_token = second_forgot.json()["development_token"]
    assert second_token and second_token != token
    invalid = await context.client.post(
        "/api/v1/auth/password/reset",
        json={"token": "x" * 32, "password": "replacement horse battery staple"},
    )
    assert invalid.status_code == 400
    reset = await context.client.post(
        "/api/v1/auth/password/reset",
        json={"token": token, "password": "replacement horse battery staple"},
    )
    assert reset.status_code == 200
    assert (
        await context.client.post(
            "/api/v1/auth/password/reset",
            json={"token": token, "password": "another replacement battery staple"},
        )
    ).status_code == 400
    assert (
        await context.client.post(
            "/api/v1/auth/password/reset",
            json={"token": second_token, "password": "another replacement battery staple"},
        )
    ).status_code == 400
    assert (
        await context.client.get("/api/v1/auth/me", headers=authorization(old_access))
    ).status_code == 401
    old_login = await context.client.post(
        "/api/v1/auth/login",
        json={"email": context.user.email, "password": context.password},
    )
    assert old_login.status_code == 401
    new_login = await context.client.post(
        "/api/v1/auth/login",
        json={"email": context.user.email, "password": "replacement horse battery staple"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_expired_password_reset_is_rejected(context: AppContext) -> None:
    raw_token = random_token()
    with Session(context.engine) as session:
        from zentrapi.models import PasswordReset

        session.add(
            PasswordReset(
                user_id=context.user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
        session.commit()
    response = await context.client.post(
        "/api/v1/auth/password/reset",
        json={"token": raw_token, "password": "replacement horse battery staple"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_invitation_acceptance_and_replay(context: AppContext) -> None:
    authenticated = await login(context)
    headers = authorization(str(authenticated["access_token"]))
    created = await context.client.post(
        "/api/v1/members/invitations",
        headers=headers,
        json={"email": "new-member@zentrapi.example", "role": "license_manager"},
    )
    token = created.json()["development_token"]
    invalid = await context.client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": "z" * 32, "password": "member correct horse staple"},
    )
    assert invalid.status_code == 400
    accepted = await context.client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": token, "password": "member correct horse staple"},
    )
    assert accepted.status_code == 200
    replay = await context.client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": token, "password": "member correct horse staple"},
    )
    assert replay.status_code == 400
    member_login = await context.client.post(
        "/api/v1/auth/login",
        json={"email": "new-member@zentrapi.example", "password": "member correct horse staple"},
    )
    assert member_login.status_code == 200
    assert "license:manage" in member_login.json()["capabilities"]


@pytest.mark.asyncio
async def test_existing_user_invitation_requires_their_password(context: AppContext) -> None:
    raw_token = random_token()
    existing_password = "existing user battery staple"
    with Session(context.engine) as session:
        existing = User(
            email="existing@zentrapi.example",
            password_hash=hash_password(existing_password),
        )
        session.add(existing)
        session.flush()
        session.add(
            Invitation(
                organization_id=context.organization.id,
                email=existing.email,
                role=Role.VIEWER,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        session.commit()
    rejected = await context.client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": raw_token, "password": "wrong existing password"},
    )
    assert rejected.status_code == 401
    accepted = await context.client.post(
        "/api/v1/auth/invitations/accept",
        json={"token": raw_token, "password": existing_password},
    )
    assert accepted.status_code == 200


@pytest.mark.asyncio
async def test_organization_switch_and_account_without_membership(context: AppContext) -> None:
    with Session(context.engine) as session:
        second = Organization(slug="second", name="Second")
        session.add(second)
        session.flush()
        session.add(
            Membership(
                organization_id=second.id,
                user_id=context.user.id,
                role=Role.AUDITOR,
            )
        )
        no_org = User(
            email="platform-only@zentrapi.example",
            password_hash=hash_password("platform only battery staple"),
            is_platform_admin=True,
        )
        session.add(no_org)
        session.commit()
        second_id = second.id

    signed_in = await login(context)
    headers = authorization(str(signed_in["access_token"]))
    switched = await context.client.post(
        "/api/v1/auth/switch-organization",
        headers=headers,
        json={"organization_id": str(second_id)},
    )
    assert switched.status_code == 200
    assert switched.json()["active_organization_id"] == str(second_id)
    assert "audit:read" in switched.json()["capabilities"]

    no_org_login = await context.client.post(
        "/api/v1/auth/login",
        json={
            "email": "platform-only@zentrapi.example",
            "password": "platform only battery staple",
        },
    )
    assert no_org_login.status_code == 200
    assert no_org_login.json()["active_organization_id"] is None
    no_org_headers = authorization(no_org_login.json()["access_token"])
    current = await context.client.get("/api/v1/organizations/current", headers=no_org_headers)
    assert current.status_code == 409
    tenant_route = await context.client.get("/api/v1/products", headers=no_org_headers)
    assert tenant_route.status_code == 409


@pytest.mark.asyncio
async def test_missing_and_invalid_authentication_paths(context: AppContext) -> None:
    assert (await context.client.post("/api/v1/auth/refresh")).status_code == 401
    assert (await context.client.post("/api/v1/auth/logout")).status_code == 200
    assert (await context.client.get("/api/v1/auth/me")).status_code == 401
    assert (
        await context.client.get("/api/v1/auth/me", headers={"Authorization": "Bearer malformed"})
    ).status_code == 401
    bad_login = await context.client.post(
        "/api/v1/auth/login",
        json={"email": context.user.email, "password": "definitely incorrect"},
    )
    assert bad_login.status_code == 401


@pytest.mark.asyncio
async def test_login_rate_limit_returns_standard_headers(context: AppContext) -> None:
    context.settings.login_rate_limit = 1
    payload = {"email": context.user.email, "password": "definitely incorrect"}
    first = await context.client.post("/api/v1/auth/login", json=payload)
    assert first.status_code == 401
    assert first.headers["RateLimit-Limit"] == "1"
    assert first.headers["RateLimit-Remaining"] == "0"
    second = await context.client.post("/api/v1/auth/login", json=payload)
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1
