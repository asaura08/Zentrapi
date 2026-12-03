from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import col, select

from ..dependencies import Principal, SessionDep, require, require_platform_admin
from ..domain import Permission
from ..models import Plan, Product
from ..schemas import (
    Page,
    PlanCreate,
    PlanUpdate,
    PlanView,
    ProductCreate,
    ProductUpdate,
    ProductView,
)
from ..services.audit import record_audit

router = APIRouter(tags=["catalog"])


@router.get("/products", response_model=Page[ProductView])
def list_products(
    _principal: Annotated[Principal, Depends(require(Permission.CATALOG_READ))],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    active: bool | None = None,
) -> Page[ProductView]:
    filters: list[ColumnElement[bool]] = []
    if search:
        needle = f"%{search.strip()}%"
        filters.append(col(Product.name).ilike(needle) | col(Product.slug).ilike(needle))
    if active is not None:
        filters.append(col(Product.is_active) == active)
    total = session.exec(select(func.count()).select_from(Product).where(*filters)).one()
    products = session.exec(
        select(Product)
        .where(*filters)
        .order_by(col(Product.name))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[ProductView.model_validate(product) for product in products],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/products", response_model=ProductView, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    session: SessionDep,
) -> ProductView:
    product = Product(**payload.model_dump())
    session.add(product)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Product slug exists"
        ) from exc
    record_audit(
        session,
        action="catalog.product_created",
        resource_type="product",
        resource_id=product.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    session.commit()
    return ProductView.model_validate(product)


@router.patch("/products/{product_id}", response_model=ProductView)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    session: SessionDep,
) -> ProductView:
    product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    session.add(product)
    record_audit(
        session,
        action="catalog.product_updated",
        resource_type="product",
        resource_id=product.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    session.commit()
    session.refresh(product)
    return ProductView.model_validate(product)


@router.get("/plans", response_model=Page[PlanView])
def list_plans(
    _principal: Annotated[Principal, Depends(require(Permission.CATALOG_READ))],
    session: SessionDep,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: str | None = None,
    product_id: UUID | None = None,
    active: bool | None = None,
) -> Page[PlanView]:
    filters: list[ColumnElement[bool]] = []
    if search:
        filters.append(col(Plan.name).ilike(f"%{search.strip()}%"))
    if product_id:
        filters.append(col(Plan.product_id) == product_id)
    if active is not None:
        filters.append(col(Plan.is_active) == active)
    total = session.exec(select(func.count()).select_from(Plan).where(*filters)).one()
    plans = session.exec(
        select(Plan)
        .where(*filters)
        .order_by(col(Plan.name))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page(
        items=[PlanView.model_validate(plan) for plan in plans],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/plans", response_model=PlanView, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: PlanCreate,
    request: Request,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    session: SessionDep,
) -> PlanView:
    product = session.get(Product, payload.product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    plan = Plan(**payload.model_dump())
    session.add(plan)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Plan already exists"
        ) from exc
    record_audit(
        session,
        action="catalog.plan_created",
        resource_type="plan",
        resource_id=plan.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    session.commit()
    return PlanView.model_validate(plan)


@router.patch("/plans/{plan_id}", response_model=PlanView)
def update_plan(
    plan_id: UUID,
    payload: PlanUpdate,
    request: Request,
    principal: Annotated[Principal, Depends(require_platform_admin)],
    session: SessionDep,
) -> PlanView:
    plan = session.get(Plan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(plan, field, value)
    session.add(plan)
    record_audit(
        session,
        action="catalog.plan_updated",
        resource_type="plan",
        resource_id=plan.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    session.commit()
    session.refresh(plan)
    return PlanView.model_validate(plan)
