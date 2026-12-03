from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlmodel import col, select

from ..config import Settings
from ..dependencies import Principal, SessionDep, get_settings_from_request, require
from ..domain import Permission, ProcessingStatus, SubscriptionStatus
from ..models import BillingAccount, Organization, Plan, Subscription
from ..schemas import (
    CheckoutRequest,
    CheckoutResponse,
    MessageResponse,
    PortalRequest,
    PortalResponse,
    SubscriptionView,
)
from ..services.audit import record_audit
from ..services.billing import (
    BillingProvider,
    WebhookRejected,
    checkout_idempotency_key,
    customer_idempotency_key,
    portal_idempotency_key,
    process_billing_event,
)

router = APIRouter(prefix="/billing", tags=["billing"])


def get_billing_provider(request: Request) -> BillingProvider:
    return cast(BillingProvider, request.app.state.billing_provider)


def _validate_return_url(value: str, settings: Settings) -> None:
    configured = urlsplit(str(settings.frontend_origin))
    candidate = urlsplit(value)
    if (
        candidate.scheme != configured.scheme
        or candidate.netloc != configured.netloc
        or not candidate.path.startswith("/")
        or candidate.username is not None
        or candidate.password is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Billing redirects must use the configured frontend origin",
        )


def _lock_organization(session: SessionDep, organization_id: UUID) -> Organization:
    organization = session.exec(
        select(Organization).where(col(Organization.id) == organization_id).with_for_update()
    ).one()
    return organization


def _billing_account(
    session: SessionDep,
    *,
    provider: BillingProvider,
    organization: Organization,
    email: str,
) -> BillingAccount:
    account = session.exec(
        select(BillingAccount)
        .where(col(BillingAccount.organization_id) == organization.id)
        .with_for_update()
    ).one_or_none()
    if account is not None:
        if account.provider != provider.name:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Billing account belongs to a different provider",
            )
        return account
    try:
        customer_id = provider.create_customer(
            organization_id=organization.id,
            organization_name=organization.name,
            email=email,
            idempotency_key=customer_idempotency_key(provider.name, organization.id),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    account = BillingAccount(
        organization_id=organization.id,
        provider=provider.name,
        customer_id=customer_id,
    )
    session.add(account)
    session.flush()
    return account


def _pending_checkout(account: BillingAccount, now: datetime) -> bool:
    created_at = account.pending_checkout_created_at
    if created_at is None or account.pending_checkout_id is None:
        return False
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    return created_at > now - timedelta(minutes=30)


@router.get("/subscription", response_model=SubscriptionView | None)
def get_subscription(
    principal: Annotated[Principal, Depends(require(Permission.BILLING_READ))],
    session: SessionDep,
) -> SubscriptionView | None:
    assert principal.organization is not None
    subscription = session.exec(
        select(Subscription)
        .where(col(Subscription.organization_id) == principal.organization.id)
        .order_by(col(Subscription.latest_event_created).desc())
    ).first()
    return SubscriptionView.model_validate(subscription) if subscription else None


@router.post("/checkout", response_model=CheckoutResponse)
def create_checkout(
    payload: CheckoutRequest,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.BILLING_MANAGE))],
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    provider: Annotated[BillingProvider, Depends(get_billing_provider)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=255)],
) -> CheckoutResponse:
    assert principal.organization is not None
    organization = _lock_organization(session, principal.organization.id)
    plan = session.get(Plan, payload.plan_id)
    if plan is None or not plan.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    _validate_return_url(payload.success_url, settings)
    _validate_return_url(payload.cancel_url, settings)
    existing_subscription = session.exec(
        select(Subscription).where(
            col(Subscription.organization_id) == organization.id,
            col(Subscription.status).in_(
                {
                    SubscriptionStatus.TRIALING,
                    SubscriptionStatus.ACTIVE,
                    SubscriptionStatus.PAST_DUE,
                    SubscriptionStatus.UNPAID,
                }
            ),
        )
    ).first()
    if existing_subscription is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active subscription already exists; use the billing portal",
        )
    account = _billing_account(
        session,
        provider=provider,
        organization=organization,
        email=principal.user.email,
    )
    request_key_hash = checkout_idempotency_key(organization.id, plan.id, idempotency_key)
    now = datetime.now(UTC)
    if _pending_checkout(account, now):
        if (
            account.pending_checkout_key_hash == request_key_hash
            and account.pending_checkout_plan_id == plan.id
        ):
            return CheckoutResponse(
                provider=provider.name,
                checkout_url=account.pending_checkout_url,
                checkout_session_id=cast(str, account.pending_checkout_id),
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A checkout session is already pending",
        )
    try:
        result = provider.create_checkout(
            organization_id=organization.id,
            customer_id=account.customer_id,
            plan=plan,
            success_url=payload.success_url,
            cancel_url=payload.cancel_url,
            idempotency_key=request_key_hash,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    account.pending_checkout_id = result.checkout_session_id
    account.pending_checkout_url = result.checkout_url
    account.pending_checkout_plan_id = plan.id
    account.pending_checkout_key_hash = request_key_hash
    account.pending_checkout_created_at = now
    session.add(account)
    record_audit(
        session,
        action="billing.checkout_created",
        resource_type="plan",
        resource_id=plan.id,
        organization_id=organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        details={"provider": provider.name},
    )
    session.commit()
    return result


@router.post("/portal", response_model=PortalResponse)
def create_portal(
    payload: PortalRequest,
    request: Request,
    principal: Annotated[Principal, Depends(require(Permission.BILLING_MANAGE))],
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings_from_request)],
    provider: Annotated[BillingProvider, Depends(get_billing_provider)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=255)],
) -> PortalResponse:
    assert principal.organization is not None
    organization = _lock_organization(session, principal.organization.id)
    _validate_return_url(payload.return_url, settings)
    account = session.exec(
        select(BillingAccount)
        .where(col(BillingAccount.organization_id) == organization.id)
        .with_for_update()
    ).one_or_none()
    if account is None or account.provider != provider.name:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Billing account is not configured",
        )
    try:
        result = provider.create_portal(
            customer_id=account.customer_id,
            return_url=payload.return_url,
            idempotency_key=portal_idempotency_key(organization.id, idempotency_key),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    record_audit(
        session,
        action="billing.portal_created",
        resource_type="billing_account",
        resource_id=account.id,
        organization_id=organization.id,
        actor_user_id=principal.user.id,
        request_id=getattr(request.state, "request_id", None),
        details={"provider": provider.name},
    )
    session.commit()
    return result


@router.post("/webhooks/{provider_name}", response_model=MessageResponse)
async def receive_webhook(
    provider_name: str,
    request: Request,
    session: SessionDep,
    provider: Annotated[BillingProvider, Depends(get_billing_provider)],
    stripe_signature: Annotated[str | None, Header(alias="Stripe-Signature")] = None,
    fixture_signature: Annotated[str | None, Header(alias="X-Zentrapi-Signature")] = None,
) -> MessageResponse:
    if provider_name != provider.name:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not configured")
    body = await request.body()
    signature = stripe_signature if provider.name == "stripe" else fixture_signature
    try:
        event = provider.verify_webhook(body, signature)
        event_row, created = process_billing_event(
            session,
            provider=provider.name,
            event=event,
            payload_hash=hashlib.sha256(body).hexdigest(),
        )
    except WebhookRejected as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    session.commit()
    if event_row.status == ProcessingStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Webhook event could not be applied",
        )
    return MessageResponse(message="Webhook processed" if created else "Webhook already processed")
