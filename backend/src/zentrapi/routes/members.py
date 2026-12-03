from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlmodel import col, select

from ..config import Settings
from ..dependencies import Principal, SessionDep, get_settings_from_request, require
from ..domain import Permission, Role
from ..models import Invitation, Membership, Organization, User
from ..schemas import (
    InvitationCreate,
    InvitationCreated,
    InvitationView,
    MemberRoleUpdate,
    MemberView,
    MessageResponse,
    Page,
)
from ..security import hash_token, random_token
from ..services.audit import record_audit
from ..services.email import EmailDeliveryError, EmailSender, get_email_sender

router = APIRouter(prefix="/members", tags=["members"])


def _member_view(membership: Membership, user: User) -> MemberView:
    return MemberView(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        role=membership.role,
        created_at=membership.created_at,
    )


@router.get("", response_model=Page[MemberView])
def list_members(
    principal: Annotated[Principal, Depends(require(Permission.MEMBER_READ))],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    role: Role | None = None,
) -> Page[MemberView]:
    assert principal.organization is not None
    filters = [col(Membership.organization_id) == principal.organization.id]
    if search:
        filters.append(col(User.email).ilike(f"%{search.strip()}%"))
    if role:
        filters.append(col(Membership.role) == role)
    base = (
        select(Membership, User).join(User, col(User.id) == col(Membership.user_id)).where(*filters)
    )
    total = session.exec(
        select(func.count()).select_from(Membership).join(User).where(*filters)
    ).one()
    rows = session.exec(
        base.order_by(col(User.email)).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return Page(
        items=[_member_view(membership, user) for membership, user in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/invitations",
    response_model=InvitationCreated,
    status_code=status.HTTP_201_CREATED,
)
def invite_member(
    payload: InvitationCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.MEMBER_MANAGE))],
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> InvitationCreated:
    assert principal.organization is not None
    email = payload.email.lower()
    existing_user = session.exec(select(User).where(col(User.email) == email)).one_or_none()
    if (
        existing_user
        and session.exec(
            select(Membership).where(
                col(Membership.organization_id) == principal.organization.id,
                col(Membership.user_id) == existing_user.id,
            )
        ).first()
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User is already a member")
    now = datetime.now(UTC)
    pending = session.exec(
        select(Invitation).where(
            col(Invitation.organization_id) == principal.organization.id,
            col(Invitation.email) == email,
            col(Invitation.consumed_at).is_(None),
            col(Invitation.expires_at) > now,
        )
    ).first()
    if pending:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invitation is pending")
    raw_token = random_token()
    invitation = Invitation(
        organization_id=principal.organization.id,
        email=email,
        role=payload.role,
        token_hash=hash_token(raw_token),
        expires_at=now + timedelta(days=7),
    )
    session.add(invitation)
    session.flush()
    record_audit(
        session,
        action="member.invited",
        resource_type="invitation",
        resource_id=invitation.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        details={"role": payload.role.value},
    )
    invitation_url = (
        f"{str(settings.frontend_origin).rstrip('/')}/invite#token={quote(raw_token, safe='')}"
    )
    try:
        email_sender.send_invitation(
            email,
            principal.organization.name,
            payload.role.value,
            invitation_url,
        )
    except EmailDeliveryError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Invitation could not be delivered",
        ) from exc
    result = InvitationCreated(
        invitation=InvitationView.model_validate(invitation),
        development_token=raw_token if settings.environment in {"local", "test"} else None,
    )
    session.commit()
    return result


def _membership_or_404(
    session: SessionDep, organization_id: UUID, membership_id: UUID
) -> Membership:
    membership = session.exec(
        select(Membership).where(
            col(Membership.id) == membership_id,
            col(Membership.organization_id) == organization_id,
        )
    ).one_or_none()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    return membership


def _protect_last_admin(session: SessionDep, membership: Membership) -> None:
    if membership.role != Role.TENANT_ADMIN:
        return
    organization = session.exec(
        select(Organization)
        .where(col(Organization.id) == membership.organization_id)
        .with_for_update()
    ).one_or_none()
    if organization is None:
        raise RuntimeError("Membership references a missing organization")
    admins = session.exec(
        select(func.count())
        .select_from(Membership)
        .where(
            col(Membership.organization_id) == membership.organization_id,
            col(Membership.role) == Role.TENANT_ADMIN,
        )
    ).one()
    if admins <= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An organization must retain at least one tenant admin",
        )


@router.patch("/{membership_id}", response_model=MemberView)
def update_member(
    membership_id: UUID,
    payload: MemberRoleUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.MEMBER_MANAGE))],
    session: SessionDep,
) -> MemberView:
    assert principal.organization is not None
    membership = _membership_or_404(session, principal.organization.id, membership_id)
    if membership.role == Role.TENANT_ADMIN and payload.role != Role.TENANT_ADMIN:
        _protect_last_admin(session, membership)
    membership.role = payload.role
    session.add(membership)
    record_audit(
        session,
        action="member.role_updated",
        resource_type="membership",
        resource_id=membership.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        details={"role": payload.role.value},
    )
    session.commit()
    user = session.get(User, membership.user_id)
    assert user is not None
    return _member_view(membership, user)


@router.delete("/{membership_id}", response_model=MessageResponse)
def remove_member(
    membership_id: UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.MEMBER_MANAGE))],
    session: SessionDep,
) -> MessageResponse:
    assert principal.organization is not None
    membership = _membership_or_404(session, principal.organization.id, membership_id)
    _protect_last_admin(session, membership)
    session.delete(membership)
    record_audit(
        session,
        action="member.removed",
        resource_type="membership",
        resource_id=membership.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    session.commit()
    return MessageResponse(message="Member removed")
