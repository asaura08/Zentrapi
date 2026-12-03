from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlmodel import Session, col, select

from ..config import Settings
from ..domain import ROLE_PERMISSIONS, AccountStatus, Permission
from ..models import Membership, Organization, RefreshSession, User
from ..schemas import AuthResponse, OrganizationView, UserView
from ..security import KeyPair, create_access_token, hash_token, random_token


class RefreshRejected(ValueError):
    pass


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def memberships_for_user(session: Session, user_id: UUID) -> list[tuple[Membership, Organization]]:
    rows = session.exec(
        select(Membership, Organization)
        .join(Organization, col(Organization.id) == col(Membership.organization_id))
        .where(
            col(Membership.user_id) == user_id,
            col(Organization.status) == AccountStatus.ACTIVE,
        )
        .order_by(col(Organization.name))
    ).all()
    return list(rows)


def active_membership(
    memberships: list[tuple[Membership, Organization]], organization_id: UUID | None
) -> tuple[Membership, Organization] | None:
    if organization_id is None:
        return memberships[0] if memberships else None
    return next(
        ((membership, org) for membership, org in memberships if org.id == organization_id),
        None,
    )


def create_refresh_session(
    session: Session,
    settings: Settings,
    *,
    user_id: UUID,
    organization_id: UUID | None,
    family_id: UUID | None = None,
    generation: int = 0,
) -> tuple[RefreshSession, str]:
    raw_token = random_token()
    row = RefreshSession(
        family_id=family_id or uuid4(),
        generation=generation,
        user_id=user_id,
        active_organization_id=organization_id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
    )
    session.add(row)
    session.flush()
    return row, raw_token


def rotate_refresh_session(
    session: Session,
    settings: Settings,
    raw_token: str,
    *,
    requested_organization_id: UUID | None = None,
) -> tuple[User, RefreshSession, str]:
    current = session.exec(
        select(RefreshSession)
        .where(col(RefreshSession.token_hash) == hash_token(raw_token))
        .with_for_update()
    ).one_or_none()
    now = datetime.now(UTC)
    if current is None:
        raise RefreshRejected("Refresh session is invalid")
    if current.used_at is not None or current.revoked_at is not None:
        session.exec(
            update(RefreshSession)
            .where(col(RefreshSession.family_id) == current.family_id)
            .values(revoked_at=now)
        )
        session.commit()
        raise RefreshRejected("Refresh token reuse detected")
    if _aware(current.expires_at) <= now:
        current.revoked_at = now
        session.add(current)
        session.commit()
        raise RefreshRejected("Refresh session has expired")

    user = session.get(User, current.user_id)
    if user is None or not user.is_active:
        raise RefreshRejected("Account is unavailable")
    memberships = memberships_for_user(session, user.id)
    organization_id = (
        requested_organization_id
        if requested_organization_id is not None
        else current.active_organization_id
    )
    selected = active_membership(memberships, organization_id)
    if requested_organization_id is not None and selected is None:
        raise RefreshRejected("Organization membership is unavailable")
    if selected is None and memberships:
        selected = memberships[0]
    organization_id = selected[1].id if selected else None

    current.used_at = now
    session.add(current)
    replacement, replacement_token = create_refresh_session(
        session,
        settings,
        user_id=user.id,
        organization_id=organization_id,
        family_id=current.family_id,
        generation=current.generation + 1,
    )
    return user, replacement, replacement_token


def build_auth_response(
    session: Session,
    settings: Settings,
    keys: KeyPair,
    *,
    user: User,
    refresh_session: RefreshSession,
) -> AuthResponse:
    memberships = memberships_for_user(session, user.id)
    selected = active_membership(memberships, refresh_session.active_organization_id)
    active_organization_id = selected[1].id if selected else None
    permissions = (
        frozenset(Permission)
        if user.is_platform_admin
        else ROLE_PERMISSIONS.get(selected[0].role, frozenset())
        if selected
        else frozenset()
    )
    return AuthResponse(
        access_token=create_access_token(
            settings,
            keys,
            user_id=user.id,
            session_id=refresh_session.id,
            organization_id=active_organization_id,
        ),
        expires_in=settings.access_token_minutes * 60,
        user=UserView.model_validate(user),
        organizations=[
            OrganizationView(
                id=organization.id,
                slug=organization.slug,
                name=organization.name,
                status=organization.status.value,
                role=membership.role,
            )
            for membership, organization in memberships
        ],
        active_organization_id=active_organization_id,
        capabilities=sorted(permission.value for permission in permissions),
    )
