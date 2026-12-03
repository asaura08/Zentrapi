from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlmodel import col, select

from ..dependencies import Principal, PrincipalDep, SessionDep, require_platform_admin
from ..domain import Role
from ..models import Membership, Organization
from ..schemas import OrganizationCreate, OrganizationView, Page
from ..services.audit import record_audit

router = APIRouter(tags=["organizations"])


def _view(organization: Organization, role: Role | None = None) -> OrganizationView:
    return OrganizationView(
        id=organization.id,
        slug=organization.slug,
        name=organization.name,
        status=organization.status.value,
        role=role,
    )


@router.get("/organizations", response_model=Page[OrganizationView])
def list_organizations(
    principal: PrincipalDep,
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> Page[OrganizationView]:
    query = (
        select(Organization, Membership)
        .join(Membership, col(Membership.organization_id) == col(Organization.id))
        .where(col(Membership.user_id) == principal.user.id)
        .order_by(col(Organization.name))
    )
    total = session.exec(
        select(func.count())
        .select_from(Membership)
        .where(col(Membership.user_id) == principal.user.id)
    ).one()
    rows = session.exec(query.offset((page - 1) * page_size).limit(page_size)).all()
    return Page(
        items=[_view(organization, membership.role) for organization, membership in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/organizations/current", response_model=OrganizationView)
def current_organization(principal: PrincipalDep) -> OrganizationView:
    if principal.organization is None or principal.membership is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No organization selected")
    return _view(principal.organization, principal.membership.role)


@router.post("/organizations", response_model=OrganizationView, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    session: SessionDep,
) -> OrganizationView:
    if session.exec(select(Organization).where(col(Organization.slug) == payload.slug)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Slug is already in use")
    organization = Organization(slug=payload.slug, name=payload.name)
    session.add(organization)
    session.flush()
    session.add(
        Membership(
            organization_id=organization.id,
            user_id=principal.user.id,
            role=Role.TENANT_ADMIN,
        )
    )
    record_audit(
        session,
        action="organization.created",
        resource_type="organization",
        resource_id=organization.id,
        organization_id=organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    session.commit()
    session.refresh(organization)
    return _view(organization, Role.TENANT_ADMIN)


@router.get("/platform/organizations", response_model=Page[OrganizationView])
def platform_organizations(
    _principal: Annotated[Principal, Depends(require_platform_admin)],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
) -> Page[OrganizationView]:
    filters = []
    if search:
        needle = f"%{search.strip()}%"
        filters.append(col(Organization.name).ilike(needle) | col(Organization.slug).ilike(needle))
    total = session.exec(select(func.count()).select_from(Organization).where(*filters)).one()
    organizations = session.exec(
        select(Organization)
        .where(*filters)
        .order_by(col(Organization.name))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[_view(organization) for organization in organizations],
        total=total,
        page=page,
        page_size=page_size,
    )
