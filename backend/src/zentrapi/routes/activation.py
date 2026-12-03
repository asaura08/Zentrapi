from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlmodel import col, select

from ..challenges import Challenge, ChallengeStore
from ..config import Settings
from ..dependencies import SessionDep, get_settings_from_request
from ..domain import ActivationStatus, ChallengePurpose, LicenseStatus
from ..models import DeviceActivation, License, Plan
from ..schemas import (
    ActivationChallengeRequest,
    ActivationChallengeResponse,
    ActivationCompleteRequest,
    ActivationCompleteResponse,
)
from ..security import (
    KeyPair,
    b64url,
    b64url_decode,
    create_entitlement,
    hash_device_key,
    hash_token,
)
from ..services.audit import record_audit

router = APIRouter(prefix="/activations", tags=["device activation"])


def get_challenge_store(request: Request) -> ChallengeStore:
    return cast(ChallengeStore, request.app.state.challenge_store)


def get_license_keys(request: Request) -> KeyPair:
    return cast(KeyPair, request.app.state.license_keys)


def _credential_license(session: SessionDep, credential: str) -> License:
    try:
        identifier, secret = credential.split(".", 1)
        if not identifier.startswith("znt_"):
            raise ValueError
        license_id = UUID(identifier[4:])
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Activation credential is invalid",
        ) from exc
    license_row = session.get(License, license_id)
    if license_row is None or not secrets.compare_digest(
        license_row.activation_secret_hash, hash_token(secret)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Activation credential is invalid",
        )
    return license_row


def _decode_device_key(encoded: str) -> bytes:
    try:
        raw = b64url_decode(encoded)
        Ed25519PublicKey.from_public_bytes(raw)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Device key must be a base64url Ed25519 public key",
        ) from exc
    if len(raw) != 32:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Device key must be 32 bytes",
        )
    return raw


def _challenge_message(challenge: Challenge) -> str:
    return ":".join(
        (
            "zentrapi",
            "v1",
            challenge.challenge_id,
            challenge.nonce,
            challenge.purpose.value,
            str(challenge.license_id),
            challenge.device_public_key,
        )
    )


def _license_available(license_row: License) -> None:
    now = datetime.now(UTC)
    expires_at = license_row.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if license_row.status != LicenseStatus.ACTIVE or (expires_at is not None and expires_at <= now):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="License is unavailable")


@router.post("/challenge", response_model=ActivationChallengeResponse)
async def create_challenge(
    payload: ActivationChallengeRequest,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    store: Annotated[ChallengeStore, Depends(get_challenge_store)],
) -> ActivationChallengeResponse:
    device_key = _decode_device_key(payload.device_public_key)
    canonical_key = b64url(device_key)
    activation_id = None
    license_row: License | None
    if payload.purpose == ChallengePurpose.ACTIVATE:
        if payload.activation_credential is None or payload.activation_id is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Activation requires exactly one activation credential",
            )
        license_row = _credential_license(session, payload.activation_credential)
    else:
        if payload.activation_id is None or payload.activation_credential is not None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Refresh and deactivation require exactly one activation ID",
            )
        activation = session.get(DeviceActivation, payload.activation_id)
        if activation is None or activation.device_key_hash != hash_device_key(device_key):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Activation not found"
            )
        activation_id = activation.id
        license_row = session.get(License, activation.license_id)
        if license_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found")
    if license_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found")
    _license_available(license_row)
    challenge = Challenge(
        challenge_id=b64url(secrets.token_bytes(24)),
        nonce=b64url(secrets.token_bytes(32)),
        purpose=payload.purpose,
        license_id=license_row.id,
        device_public_key=canonical_key,
        activation_id=activation_id,
    )
    await store.put(challenge, settings.challenge_ttl_seconds)
    return ActivationChallengeResponse(
        challenge_id=challenge.challenge_id,
        nonce=challenge.nonce,
        message=_challenge_message(challenge),
        expires_in=settings.challenge_ttl_seconds,
    )


@router.post("/complete", response_model=ActivationCompleteResponse)
async def complete_challenge(
    payload: ActivationCompleteRequest,
    request: Request,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    store: Annotated[ChallengeStore, Depends(get_challenge_store)],
    license_keys: Annotated[KeyPair, Depends(get_license_keys)],
) -> ActivationCompleteResponse:
    challenge = await store.pop(payload.challenge_id)
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Challenge is expired or has already been used",
        )
    device_key = _decode_device_key(challenge.device_public_key)
    try:
        signature = b64url_decode(payload.signature)
        Ed25519PublicKey.from_public_bytes(device_key).verify(
            signature, _challenge_message(challenge).encode("utf-8")
        )
    except (ValueError, InvalidSignature) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Challenge signature is invalid",
        ) from exc

    license_row = session.exec(
        select(License).where(col(License.id) == challenge.license_id).with_for_update()
    ).one_or_none()
    if license_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found")
    _license_available(license_row)
    device_hash = hash_device_key(device_key)
    activation = session.exec(
        select(DeviceActivation).where(
            col(DeviceActivation.license_id) == license_row.id,
            col(DeviceActivation.device_key_hash) == device_hash,
        )
    ).one_or_none()
    now = datetime.now(UTC)

    if challenge.purpose == ChallengePurpose.ACTIVATE:
        active_count = session.exec(
            select(func.count())
            .select_from(DeviceActivation)
            .where(
                col(DeviceActivation.license_id) == license_row.id,
                col(DeviceActivation.status) == ActivationStatus.ACTIVE,
            )
        ).one()
        if activation is None and active_count >= license_row.max_devices:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Device limit reached")
        if activation is not None and activation.status != ActivationStatus.ACTIVE:
            if active_count >= license_row.max_devices:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT, detail="Device limit reached"
                )
            activation.status = ActivationStatus.ACTIVE
        if activation is None:
            activation = DeviceActivation(
                license_id=license_row.id,
                device_key_hash=device_hash,
                device_public_key=challenge.device_public_key,
                label=payload.device_label,
            )
        elif payload.device_label is not None:
            activation.label = payload.device_label
    else:
        if (
            activation is None
            or activation.id != challenge.activation_id
            or activation.status != ActivationStatus.ACTIVE
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Activation not found"
            )

    assert activation is not None
    activation.last_seen_at = now
    if challenge.purpose == ChallengePurpose.DEACTIVATE:
        activation.status = ActivationStatus.REVOKED
        license_row.revision += 1
        session.add(license_row)
    session.add(activation)
    session.flush()
    action = {
        ChallengePurpose.ACTIVATE: "activation.activated",
        ChallengePurpose.REFRESH: "activation.refreshed",
        ChallengePurpose.DEACTIVATE: "activation.deactivated",
    }[challenge.purpose]
    record_audit(
        session,
        action=action,
        resource_type="device_activation",
        resource_id=activation.id,
        organization_id=license_row.organization_id,
        request_id=getattr(request.state, "request_id", None),
        details={"device_key_hash": device_hash},
    )
    if challenge.purpose == ChallengePurpose.DEACTIVATE:
        session.commit()
        return ActivationCompleteResponse(
            activation_id=activation.id,
            license_id=license_row.id,
            deactivated=True,
        )

    plan = session.get(Plan, license_row.plan_id) if license_row.plan_id else None
    entitlement = create_entitlement(
        settings,
        license_keys,
        license_id=license_row.id,
        organization_id=license_row.organization_id,
        product_id=license_row.product_id,
        device_key_hash=device_hash,
        entitlements=plan.entitlements if plan else {},
        revision=license_row.revision,
    )
    session.commit()
    return ActivationCompleteResponse(
        activation_id=activation.id,
        license_id=license_row.id,
        entitlement=entitlement,
        entitlement_expires_in=settings.entitlement_hours * 3600,
    )
