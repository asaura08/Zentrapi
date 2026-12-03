from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import update
from sqlmodel import col, select

from ..dependencies import PrincipalDep, SessionDep
from ..models import PasswordReset, RefreshSession, User
from ..schemas import ProfileUpdate, UserView
from ..security import hash_password, verify_password
from ..services.audit import record_audit

router = APIRouter(tags=["profile"])


@router.get("/profile", response_model=UserView)
def get_profile(principal: PrincipalDep) -> UserView:
    return UserView.model_validate(principal.user)


@router.patch("/profile", response_model=UserView)
def update_profile(
    payload: ProfileUpdate,
    request: Request,
    principal: PrincipalDep,
    session: SessionDep,
) -> UserView:
    if payload.email is None and payload.new_password is None:
        return UserView.model_validate(principal.user)
    if not payload.current_password or not verify_password(
        payload.current_password, principal.user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is invalid"
        )
    user = principal.user
    changed: list[str] = []
    if payload.email is not None and payload.email.lower() != user.email:
        duplicate = session.exec(
            select(User).where(
                col(User.email) == payload.email.lower(),
                col(User.id) != user.id,
            )
        ).one_or_none()
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Email is already in use"
            )
        user.email = payload.email.lower()
        changed.append("email")
    if payload.new_password is not None:
        user.password_hash = hash_password(payload.new_password)
        session.exec(
            update(RefreshSession)
            .where(
                col(RefreshSession.user_id) == user.id,
                col(RefreshSession.id) != principal.session_id,
                col(RefreshSession.revoked_at).is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        changed.append("password")
    if changed:
        session.exec(
            update(PasswordReset)
            .where(
                col(PasswordReset.user_id) == user.id,
                col(PasswordReset.consumed_at).is_(None),
            )
            .values(consumed_at=datetime.now(UTC))
        )
    session.add(user)
    record_audit(
        session,
        action="profile.updated",
        resource_type="user",
        resource_id=user.id,
        organization_id=principal.organization.id if principal.organization else None,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
        details={"fields": changed},
    )
    session.commit()
    session.refresh(user)
    return UserView.model_validate(user)
