from __future__ import annotations

import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, update
from sqlmodel import col, select

from ..dependencies import Principal, SessionDep, require
from ..domain import ActivationStatus, LicenseStatus, Permission
from ..models import DeviceActivation, License, Plan, Product
from ..schemas import (
    DeviceActivationView,
    LicenseCreate,
    LicenseCreated,
    LicenseView,
    MessageResponse,
    Page,
)
from ..security import b64url, hash_token
from ..services.audit import record_audit

router = APIRouter(prefix="/licenses", tags=["licenses"])


def _license_or_404(session: SessionDep, organization_id: UUID, license_id: UUID) -> License:
    license_row = session.exec(
        select(License).where(
            col(License.id) == license_id,
            col(License.organization_id) == organization_id,
        )
    ).one_or_none()
    if license_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found")
    return license_row


def _license_view(session: SessionDep, license_row: License) -> LicenseView:
    product = session.get(Product, license_row.product_id)
    plan = session.get(Plan, license_row.plan_id) if license_row.plan_id else None
    devices_used = session.exec(
        select(func.count())
        .select_from(DeviceActivation)
        .where(
            col(DeviceActivation.license_id) == license_row.id,
            col(DeviceActivation.status) == ActivationStatus.ACTIVE,
        )
    ).one()
    if product is None:
        raise RuntimeError("License references a missing product")
    return LicenseView(
        id=license_row.id,
        organization_id=license_row.organization_id,
        product_id=license_row.product_id,
        product_name=product.name,
        plan_id=license_row.plan_id,
        plan_name=plan.name if plan else None,
        subscription_id=license_row.subscription_id,
        label=license_row.label,
        status=license_row.status,
        max_devices=license_row.max_devices,
        devices_used=devices_used,
        revision=license_row.revision,
        expires_at=license_row.expires_at,
        created_at=license_row.created_at,
    )


@router.get("", response_model=Page[LicenseView])
def list_licenses(
    principal: Annotated[Principal, Depends(require(Permission.LICENSE_READ))],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    license_status: Annotated[LicenseStatus | None, Query(alias="status")] = None,
    product_id: UUID | None = None,
) -> Page[LicenseView]:
    assert principal.organization is not None
    filters = [col(License.organization_id) == principal.organization.id]
    if search:
        filters.append(col(License.label).ilike(f"%{search.strip()}%"))
    if license_status:
        filters.append(col(License.status) == license_status)
    if product_id:
        filters.append(col(License.product_id) == product_id)
    total = session.exec(select(func.count()).select_from(License).where(*filters)).one()
    licenses = session.exec(
        select(License)
        .where(*filters)
        .order_by(col(License.created_at).desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[_license_view(session, item) for item in licenses],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=LicenseCreated, status_code=status.HTTP_201_CREATED)
def create_license(
    payload: LicenseCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.LICENSE_MANAGE))],
    session: SessionDep,
) -> LicenseCreated:
    assert principal.organization is not None
    product = session.get(Product, payload.product_id)
    if product is None or not product.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    plan = session.get(Plan, payload.plan_id) if payload.plan_id else None
    if payload.plan_id and (plan is None or plan.product_id != product.id or not plan.is_active):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plan is invalid")
    device_limit = payload.max_devices or (plan.max_devices if plan else 1)
    secret = b64url(secrets.token_bytes(32))
    license_row = License(
        organization_id=principal.organization.id,
        product_id=product.id,
        plan_id=plan.id if plan else None,
        label=payload.label,
        activation_secret_hash=hash_token(secret),
        max_devices=device_limit,
        expires_at=payload.expires_at,
    )
    session.add(license_row)
    session.flush()
    credential = f"znt_{license_row.id}.{secret}"
    record_audit(
        session,
        action="license.created",
        resource_type="license",
        resource_id=license_row.id,
        organization_id=principal.organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        details={"product_id": str(product.id), "max_devices": device_limit},
    )
    result = LicenseCreated(
        license=_license_view(session, license_row),
        activation_credential=credential,
    )
    session.commit()
    return result


@router.get("/{license_id}", response_model=LicenseView)
def get_license(
    license_id: UUID,
    principal: Annotated[Principal, Depends(require(Permission.LICENSE_READ))],
    session: SessionDep,
) -> LicenseView:
    assert principal.organization is not None
    return _license_view(session, _license_or_404(session, principal.organization.id, license_id))


@router.post("/{license_id}/revoke", response_model=LicenseView)
def revoke_license(
    license_id: UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.LICENSE_MANAGE))],
    session: SessionDep,
) -> LicenseView:
    assert principal.organization is not None
    license_row = _license_or_404(session, principal.organization.id, license_id)
    if license_row.status != LicenseStatus.REVOKED:
        license_row.status = LicenseStatus.REVOKED
        license_row.revision += 1
        session.add(license_row)
        session.exec(
            update(DeviceActivation)
            .where(col(DeviceActivation.license_id) == license_row.id)
            .values(status=ActivationStatus.REVOKED)
        )
        record_audit(
            session,
            action="license.revoked",
            resource_type="license",
            resource_id=license_row.id,
            organization_id=principal.organization.id,
            actor_user_id=principal.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        session.commit()
    return _license_view(session, license_row)


@router.get("/{license_id}/activations", response_model=Page[DeviceActivationView])
def list_activations(
    license_id: UUID,
    principal: Annotated[Principal, Depends(require(Permission.ACTIVATION_READ))],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[DeviceActivationView]:
    assert principal.organization is not None
    license_row = _license_or_404(session, principal.organization.id, license_id)
    total = session.exec(
        select(func.count())
        .select_from(DeviceActivation)
        .where(col(DeviceActivation.license_id) == license_row.id)
    ).one()
    activations = session.exec(
        select(DeviceActivation)
        .where(col(DeviceActivation.license_id) == license_row.id)
        .order_by(col(DeviceActivation.last_seen_at).desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[DeviceActivationView.model_validate(item) for item in activations],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{license_id}/activations/{activation_id}/revoke",
    response_model=MessageResponse,
)
def revoke_activation(
    license_id: UUID,
    activation_id: UUID,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.ACTIVATION_MANAGE))],
    session: SessionDep,
) -> MessageResponse:
    assert principal.organization is not None
    _license_or_404(session, principal.organization.id, license_id)
    activation = session.exec(
        select(DeviceActivation).where(
            col(DeviceActivation.id) == activation_id,
            col(DeviceActivation.license_id) == license_id,
        )
    ).one_or_none()
    if activation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activation not found")
    if activation.status != ActivationStatus.REVOKED:
        activation.status = ActivationStatus.REVOKED
        session.add(activation)
        license_row = session.get(License, license_id)
        assert license_row is not None
        license_row.revision += 1
        session.add(license_row)
        record_audit(
            session,
            action="activation.revoked",
            resource_type="device_activation",
            resource_id=activation.id,
            organization_id=principal.organization.id,
            actor_user_id=principal.user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        session.commit()
    return MessageResponse(message="Activation revoked")
