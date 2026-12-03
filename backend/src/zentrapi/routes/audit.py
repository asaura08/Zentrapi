from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlmodel import col, select

from ..dependencies import Principal, SessionDep, require
from ..domain import Permission
from ..models import AuditEvent
from ..schemas import AuditEventView, Page

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=Page[AuditEventView])
def list_audit_events(
    principal: Annotated[Principal, Depends(require(Permission.AUDIT_READ))],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    action: str | None = None,
) -> Page[AuditEventView]:
    assert principal.organization is not None
    filters = [col(AuditEvent.organization_id) == principal.organization.id]
    if action:
        filters.append(col(AuditEvent.action) == action)
    total = session.exec(select(func.count()).select_from(AuditEvent).where(*filters)).one()
    events = session.exec(
        select(AuditEvent)
        .where(*filters)
        .order_by(col(AuditEvent.created_at).desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[AuditEventView.model_validate(event) for event in events],
        total=total,
        page=page,
        page_size=page_size,
    )
