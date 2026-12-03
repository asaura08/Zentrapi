from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlmodel import col, select

from ..dependencies import Principal, SessionDep, require
from ..domain import ActivationStatus, LicenseStatus, Permission
from ..models import (
    AuditEvent,
    DeviceActivation,
    License,
    Membership,
    Subscription,
)
from ..schemas import AuditEventView, OverviewResponse

router = APIRouter(tags=["overview"])


@router.get("/overview", response_model=OverviewResponse)
def overview(
    principal: Annotated[Principal, Depends(require(Permission.ORGANIZATION_READ))],
    session: SessionDep,
) -> OverviewResponse:
    assert principal.organization is not None
    organization_id = principal.organization.id
    organizations = session.exec(
        select(func.count())
        .select_from(Membership)
        .where(col(Membership.user_id) == principal.user.id)
    ).one()
    members = session.exec(
        select(func.count())
        .select_from(Membership)
        .where(col(Membership.organization_id) == organization_id)
    ).one()
    active_licenses = session.exec(
        select(func.count())
        .select_from(License)
        .where(
            col(License.organization_id) == organization_id,
            col(License.status) == LicenseStatus.ACTIVE,
        )
    ).one()
    device_slots_total = session.exec(
        select(func.coalesce(func.sum(col(License.max_devices)), 0)).where(
            col(License.organization_id) == organization_id,
            col(License.status) == LicenseStatus.ACTIVE,
        )
    ).one()
    device_slots_used = session.exec(
        select(func.count())
        .select_from(DeviceActivation)
        .join(License, col(License.id) == col(DeviceActivation.license_id))
        .where(
            col(License.organization_id) == organization_id,
            col(DeviceActivation.status) == ActivationStatus.ACTIVE,
        )
    ).one()
    subscription = session.exec(
        select(Subscription)
        .where(col(Subscription.organization_id) == organization_id)
        .order_by(col(Subscription.latest_event_created).desc())
    ).first()
    events = (
        session.exec(
            select(AuditEvent)
            .where(col(AuditEvent.organization_id) == organization_id)
            .order_by(col(AuditEvent.created_at).desc())
            .limit(10)
        ).all()
        if Permission.AUDIT_READ in principal.permissions
        else []
    )
    return OverviewResponse(
        organizations=organizations,
        members=members,
        active_licenses=active_licenses,
        device_slots_used=device_slots_used,
        device_slots_total=device_slots_total,
        subscription_status=subscription.status if subscription else None,
        recent_audit_events=[AuditEventView.model_validate(event) for event in events],
    )
