from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any, cast
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, col, select

from .config import Settings
from .domain import ROLE_PERMISSIONS, AccountStatus, Permission, Role
from .models import Membership, Organization, RefreshSession, User
from .security import KeyPair, decode_access_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user: User
    organization: Organization | None
    membership: Membership | None
    session_id: UUID

    @property
    def role(self) -> Role | None:
        return self.membership.role if self.membership else None

    @property
    def permissions(self) -> frozenset[Permission]:
        if self.user.is_platform_admin:
            return frozenset(Permission)
        role = self.role
        return ROLE_PERMISSIONS.get(role, frozenset()) if role is not None else frozenset()


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]


def get_settings_from_request(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_auth_keys(request: Request) -> KeyPair:
    return cast(KeyPair, request.app.state.auth_keys)


async def get_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    keys: Annotated[KeyPair, Depends(get_auth_keys)],
) -> Principal:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        claims = decode_access_token(settings, keys, credentials.credentials)
        user_id = UUID(claims["sub"])
        session_id = UUID(claims["sid"])
        organization_id = UUID(claims["org"]) if claims.get("org") else None
    except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
        raise unauthorized from exc

    refresh_session = session.get(RefreshSession, session_id)
    now = datetime.now(UTC)
    session_expires_at = (
        refresh_session.expires_at.replace(tzinfo=UTC)
        if refresh_session is not None and refresh_session.expires_at.tzinfo is None
        else refresh_session.expires_at
        if refresh_session is not None
        else None
    )
    if (
        refresh_session is None
        or refresh_session.user_id != user_id
        or refresh_session.revoked_at is not None
        or session_expires_at is None
        or session_expires_at <= now
    ):
        raise unauthorized
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized

    organization = None
    membership = None
    if organization_id is not None:
        organization = session.get(Organization, organization_id)
        membership = session.exec(
            select(Membership).where(
                col(Membership.organization_id) == organization_id,
                col(Membership.user_id) == user_id,
            )
        ).one_or_none()
        if (
            organization is None
            or organization.status != AccountStatus.ACTIVE
            or membership is None
        ):
            raise unauthorized
    return Principal(
        user=user,
        organization=organization,
        membership=membership,
        session_id=session_id,
    )


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def require(permission: Permission) -> Callable[..., Any]:
    async def dependency(principal: PrincipalDep) -> Principal:
        if permission not in principal.permissions:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
        if principal.organization is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Select an organization before performing this action",
            )
        return principal

    return dependency


def require_platform_admin(principal: PrincipalDep) -> Principal:
    if not principal.user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Platform admin required")
    return principal
