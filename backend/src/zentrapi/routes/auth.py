from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlmodel import col, select

from ..config import Settings
from ..dependencies import (
    PrincipalDep,
    SessionDep,
    get_auth_keys,
    get_settings_from_request,
)
from ..models import Invitation, Membership, PasswordReset, RefreshSession, User
from ..schemas import (
    AuthResponse,
    InvitationAcceptRequest,
    LoginRequest,
    MessageResponse,
    PasswordForgotRequest,
    PasswordForgotResponse,
    PasswordResetRequest,
    SwitchOrganizationRequest,
)
from ..security import KeyPair, hash_password, hash_token, random_token, verify_password
from ..services.audit import record_audit
from ..services.auth import (
    RefreshRejected,
    active_membership,
    build_auth_response,
    create_refresh_session,
    memberships_for_user,
    rotate_refresh_session,
)
from ..services.email import EmailDeliveryError, EmailSender, get_email_sender

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
_DUMMY_PASSWORD_HASH = hash_password("zentrapi-login-timing-placeholder")


def _set_refresh_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_days * 86_400,
        path=settings.refresh_cookie_path,
        secure=settings.secure_cookie,
        httponly=True,
        samesite="strict",
    )


def _delete_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=settings.refresh_cookie_path,
        secure=settings.secure_cookie,
        httponly=True,
        samesite="strict",
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    keys: Annotated[KeyPair, Depends(get_auth_keys)],
) -> AuthResponse:
    user = session.exec(select(User).where(User.email == payload.email.lower())).one_or_none()
    candidate_hash = (
        user.password_hash if user is not None and user.is_active else _DUMMY_PASSWORD_HASH
    )
    password_is_valid = verify_password(payload.password, candidate_hash)
    if user is None or not user.is_active or not password_is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    memberships = memberships_for_user(session, user.id)
    selected = active_membership(memberships, None)
    refresh_session, refresh_token = create_refresh_session(
        session,
        settings,
        user_id=user.id,
        organization_id=selected[1].id if selected else None,
    )
    record_audit(
        session,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        organization_id=selected[1].id if selected else None,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    result = build_auth_response(
        session, settings, keys, user=user, refresh_session=refresh_session
    )
    session.commit()
    _set_refresh_cookie(response, settings, refresh_token)
    return result


@router.post("/refresh", response_model=AuthResponse)
def refresh(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    keys: Annotated[KeyPair, Depends(get_auth_keys)],
) -> AuthResponse:
    refresh_cookie = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh cookie missing"
        )
    try:
        user, replacement, replacement_token = rotate_refresh_session(
            session, settings, refresh_cookie
        )
    except RefreshRejected as exc:
        _delete_refresh_cookie(response, settings)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    result = build_auth_response(session, settings, keys, user=user, refresh_session=replacement)
    session.commit()
    _set_refresh_cookie(response, settings, replacement_token)
    return result


@router.get("/me", response_model=AuthResponse)
def me(
    principal: PrincipalDep,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    keys: Annotated[KeyPair, Depends(get_auth_keys)],
) -> AuthResponse:
    refresh_session = session.get(RefreshSession, principal.session_id)
    if refresh_session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session unavailable")
    return build_auth_response(
        session,
        settings,
        keys,
        user=principal.user,
        refresh_session=refresh_session,
    )


@router.post("/switch-organization", response_model=AuthResponse)
def switch_organization(
    payload: SwitchOrganizationRequest,
    response: Response,
    request: Request,
    principal: PrincipalDep,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    keys: Annotated[KeyPair, Depends(get_auth_keys)],
) -> AuthResponse:
    refresh_cookie = request.cookies.get(settings.refresh_cookie_name)
    if not refresh_cookie:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh cookie missing"
        )
    try:
        user, replacement, replacement_token = rotate_refresh_session(
            session,
            settings,
            refresh_cookie,
            requested_organization_id=payload.organization_id,
        )
    except RefreshRejected as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    record_audit(
        session,
        action="auth.organization_switched",
        resource_type="organization",
        resource_id=payload.organization_id,
        organization_id=payload.organization_id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    result = build_auth_response(session, settings, keys, user=user, refresh_session=replacement)
    session.commit()
    _set_refresh_cookie(response, settings, replacement_token)
    return result


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
) -> MessageResponse:
    refresh_cookie = request.cookies.get(settings.refresh_cookie_name)
    if refresh_cookie:
        from ..security import hash_token

        refresh_session = session.exec(
            select(RefreshSession).where(RefreshSession.token_hash == hash_token(refresh_cookie))
        ).one_or_none()
        if refresh_session and refresh_session.revoked_at is None:
            refresh_session.revoked_at = datetime.now(UTC)
            session.add(refresh_session)
            session.commit()
    _delete_refresh_cookie(response, settings)
    return MessageResponse(message="Signed out")


@router.post("/password/forgot", response_model=PasswordForgotResponse)
def forgot_password(
    payload: PasswordForgotRequest,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> PasswordForgotResponse:
    user = session.exec(select(User).where(User.email == payload.email.lower())).one_or_none()
    development_token = None
    if user is not None and user.is_active:
        raw_token = random_token()
        reset = PasswordReset(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
        session.add(reset)
        session.flush()
        reset_url = (
            f"{str(settings.frontend_origin).rstrip('/')}/reset-password"
            f"#token={quote(raw_token, safe='')}"
        )
        try:
            email_sender.send_password_reset(user.email, reset_url)
        except EmailDeliveryError:
            session.rollback()
            logger.error("password reset email delivery failed")
        else:
            session.commit()
            if settings.environment in {"local", "test"}:
                development_token = raw_token
    return PasswordForgotResponse(
        message="If the account exists, password reset instructions have been issued",
        development_token=development_token,
    )


@router.post("/password/reset", response_model=MessageResponse)
def reset_password(payload: PasswordResetRequest, session: SessionDep) -> MessageResponse:
    now = datetime.now(UTC)
    reset = session.exec(
        select(PasswordReset).where(PasswordReset.token_hash == hash_token(payload.token))
    ).one_or_none()
    if reset is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token is invalid"
        )
    user = session.exec(
        select(User).where(User.id == reset.user_id).with_for_update()
    ).one_or_none()
    session.refresh(reset)
    if (
        user is None
        or reset.consumed_at is not None
        or (reset.expires_at if reset.expires_at.tzinfo else reset.expires_at.replace(tzinfo=UTC))
        <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token is invalid"
        )
    user.password_hash = hash_password(payload.password)
    session.add(user)
    for outstanding in session.exec(
        select(PasswordReset).where(
            PasswordReset.user_id == user.id,
            col(PasswordReset.consumed_at).is_(None),
        )
    ):
        outstanding.consumed_at = now
        session.add(outstanding)
    for refresh_session in session.exec(
        select(RefreshSession).where(RefreshSession.user_id == user.id)
    ):
        refresh_session.revoked_at = now
        session.add(refresh_session)
    record_audit(
        session,
        action="auth.password_reset",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
    )
    session.commit()
    return MessageResponse(message="Password updated")


@router.post("/invitations/accept", response_model=MessageResponse)
def accept_invitation(payload: InvitationAcceptRequest, session: SessionDep) -> MessageResponse:
    now = datetime.now(UTC)
    invitation = session.exec(
        select(Invitation)
        .where(Invitation.token_hash == hash_token(payload.token))
        .with_for_update()
    ).one_or_none()
    if (
        invitation is None
        or invitation.consumed_at is not None
        or (
            invitation.expires_at
            if invitation.expires_at.tzinfo
            else invitation.expires_at.replace(tzinfo=UTC)
        )
        <= now
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation is invalid")
    user = session.exec(select(User).where(User.email == invitation.email.lower())).one_or_none()
    if user is None:
        user = User(email=invitation.email.lower(), password_hash=hash_password(payload.password))
        session.add(user)
        session.flush()
    elif not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Password is invalid")
    existing = session.exec(
        select(Membership).where(
            Membership.organization_id == invitation.organization_id,
            Membership.user_id == user.id,
        )
    ).one_or_none()
    if existing is None:
        session.add(
            Membership(
                organization_id=invitation.organization_id,
                user_id=user.id,
                role=invitation.role,
            )
        )
    invitation.consumed_at = now
    session.add(invitation)
    record_audit(
        session,
        action="member.invitation_accepted",
        resource_type="membership",
        organization_id=invitation.organization_id,
        actor_user_id=user.id,
    )
    session.commit()
    return MessageResponse(message="Invitation accepted")
