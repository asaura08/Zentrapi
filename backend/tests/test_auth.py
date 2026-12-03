from __future__ import annotations

import pytest
from sqlmodel import Session, select

from zentrapi.models import RefreshSession

from .conftest import AppContext, authorization, login


@pytest.mark.asyncio
async def test_unknown_login_still_performs_password_verification(
    context: AppContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []

    def capture_verification(password: str, password_hash: str) -> bool:
        calls.append((password, password_hash))
        return False

    import zentrapi.routes.auth as auth_routes

    monkeypatch.setattr(auth_routes, "verify_password", capture_verification)
    response = await context.client.post(
        "/api/v1/auth/login",
        json={"email": "missing@zentrapi.example", "password": "candidate password"},
    )
    assert response.status_code == 401
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_login_me_refresh_and_logout(context: AppContext) -> None:
    authenticated = await login(context)
    assert authenticated["active_organization_id"] == str(context.organization.id)
    assert "license:manage" in authenticated["capabilities"]
    access = str(authenticated["access_token"])

    me = await context.client.get("/api/v1/auth/me", headers=authorization(access))
    assert me.status_code == 200
    assert me.json()["user"]["id"] == str(context.user.id)

    refreshed = await context.client.post("/api/v1/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"] != access

    assert (await context.client.post("/api/v1/auth/logout")).status_code == 200
    assert (await context.client.post("/api/v1/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_rotation_detects_reuse(context: AppContext) -> None:
    await login(context)
    original = context.client.cookies.get(context.settings.refresh_cookie_name)
    assert original
    assert (await context.client.post("/api/v1/auth/refresh")).status_code == 200
    context.client.cookies.set(context.settings.refresh_cookie_name, original)
    replay = await context.client.post("/api/v1/auth/refresh")
    assert replay.status_code == 401
    assert "reuse" in replay.json()["detail"].lower()
    with Session(context.engine) as session:
        sessions = session.exec(
            select(RefreshSession).where(RefreshSession.user_id == context.user.id)
        ).all()
        assert sessions
        assert all(item.revoked_at is not None for item in sessions)


@pytest.mark.asyncio
async def test_forgot_password_does_not_disclose_unknown_accounts(context: AppContext) -> None:
    unknown = await context.client.post(
        "/api/v1/auth/password/forgot", json={"email": "unknown@zentrapi.example"}
    )
    known = await context.client.post(
        "/api/v1/auth/password/forgot", json={"email": context.user.email}
    )
    assert unknown.status_code == known.status_code == 200
    assert unknown.json()["message"] == known.json()["message"]
    assert unknown.json()["development_token"] is None
    assert known.json()["development_token"]
