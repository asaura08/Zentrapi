from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

import stripe
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from ..domain import ProcessingStatus, SubscriptionStatus
from ..models import BillingAccount, Organization, Plan, Subscription, WebhookEvent
from ..schemas import CheckoutResponse, PortalResponse


class WebhookRejected(ValueError):
    pass


class BillingEventInvalid(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class BillingEvent:
    external_id: str
    event_type: str
    created_at: datetime
    data: dict[str, Any]


class BillingProvider(Protocol):
    name: str

    def create_customer(
        self,
        *,
        organization_id: UUID,
        organization_name: str,
        email: str,
        idempotency_key: str,
    ) -> str: ...

    def create_checkout(
        self,
        *,
        organization_id: UUID,
        customer_id: str,
        plan: Plan,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutResponse: ...

    def create_portal(
        self,
        *,
        customer_id: str,
        return_url: str,
        idempotency_key: str,
    ) -> PortalResponse: ...

    def verify_webhook(self, body: bytes, signature: str | None) -> BillingEvent: ...


class FixtureBillingProvider:
    name = "fixture"

    def __init__(self, webhook_secret: str | None) -> None:
        self.webhook_secret = webhook_secret

    def create_customer(
        self,
        *,
        organization_id: UUID,
        organization_name: str,
        email: str,
        idempotency_key: str,
    ) -> str:
        del organization_name, email, idempotency_key
        return f"fixture_customer_{organization_id.hex}"

    def create_checkout(
        self,
        *,
        organization_id: UUID,
        customer_id: str,
        plan: Plan,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutResponse:
        del organization_id, customer_id, plan, success_url, cancel_url
        return CheckoutResponse(
            provider=self.name,
            checkout_session_id=f"fixture_{idempotency_key}",
        )

    def create_portal(
        self,
        *,
        customer_id: str,
        return_url: str,
        idempotency_key: str,
    ) -> PortalResponse:
        del customer_id, return_url
        return PortalResponse(
            provider=self.name,
            portal_session_id=f"fixture_portal_{idempotency_key}",
        )

    def verify_webhook(self, body: bytes, signature: str | None) -> BillingEvent:
        if not self.webhook_secret:
            raise WebhookRejected("Fixture webhook secret is not configured")
        expected = hmac.new(self.webhook_secret.encode(), body, hashlib.sha256).hexdigest()
        if signature is None or not hmac.compare_digest(expected, signature):
            raise WebhookRejected("Webhook signature is invalid")
        try:
            event = json.loads(body)
            created = datetime.fromtimestamp(int(event["created"]), tz=UTC)
            return BillingEvent(
                external_id=str(event["id"]),
                event_type=str(event["type"]),
                created_at=created,
                data=dict(event["data"]["object"]),
            )
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise WebhookRejected("Webhook payload is invalid") from exc


class StripeBillingProvider:
    name = "stripe"

    def __init__(self, secret_key: str, webhook_secret: str) -> None:
        self.client = stripe.StripeClient(secret_key)
        self.webhook_secret = webhook_secret

    def create_customer(
        self,
        *,
        organization_id: UUID,
        organization_name: str,
        email: str,
        idempotency_key: str,
    ) -> str:
        customer = self.client.customers.create(
            {
                "name": organization_name,
                "email": email,
                "metadata": {"organization_id": str(organization_id)},
            },
            options={"idempotency_key": idempotency_key},
        )
        return customer.id

    def create_checkout(
        self,
        *,
        organization_id: UUID,
        customer_id: str,
        plan: Plan,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutResponse:
        if not plan.stripe_price_id:
            raise ValueError("Plan is not connected to a Stripe price")
        checkout = self.client.checkout.sessions.create(
            {
                "mode": "subscription",
                "line_items": [{"price": plan.stripe_price_id, "quantity": 1}],
                "success_url": success_url,
                "cancel_url": cancel_url,
                "customer": customer_id,
                "client_reference_id": str(organization_id),
                "metadata": {
                    "organization_id": str(organization_id),
                    "plan_id": str(plan.id),
                },
                "subscription_data": {
                    "metadata": {
                        "organization_id": str(organization_id),
                        "plan_id": str(plan.id),
                    }
                },
            },
            options={"idempotency_key": idempotency_key},
        )
        return CheckoutResponse(
            provider=self.name,
            checkout_url=checkout.url,
            checkout_session_id=checkout.id,
        )

    def create_portal(
        self,
        *,
        customer_id: str,
        return_url: str,
        idempotency_key: str,
    ) -> PortalResponse:
        portal = self.client.billing_portal.sessions.create(
            {"customer": customer_id, "return_url": return_url},
            options={"idempotency_key": idempotency_key},
        )
        return PortalResponse(
            provider=self.name,
            portal_url=portal.url,
            portal_session_id=portal.id,
        )

    def verify_webhook(self, body: bytes, signature: str | None) -> BillingEvent:
        if signature is None:
            raise WebhookRejected("Stripe signature is missing")
        try:
            event = stripe.Webhook.construct_event(  # type: ignore[no-untyped-call]
                body, signature, self.webhook_secret
            )
            data = event["data"]["object"]
            return BillingEvent(
                external_id=str(event["id"]),
                event_type=str(event["type"]),
                created_at=datetime.fromtimestamp(int(event["created"]), tz=UTC),
                data=dict(data),
            )
        except (ValueError, stripe.SignatureVerificationError, KeyError, TypeError) as exc:
            raise WebhookRejected("Stripe webhook is invalid") from exc


def build_billing_provider(
    provider: str,
    *,
    fixture_secret: str | None,
    stripe_secret_key: str | None,
    stripe_webhook_secret: str | None,
) -> BillingProvider:
    if provider == "fixture":
        return FixtureBillingProvider(fixture_secret)
    if not stripe_secret_key or not stripe_webhook_secret:
        raise ValueError("Stripe billing settings are incomplete")
    return StripeBillingProvider(stripe_secret_key, stripe_webhook_secret)


def _subscription_status(value: str) -> SubscriptionStatus:
    try:
        return SubscriptionStatus(value)
    except ValueError as exc:
        raise BillingEventInvalid("unsupported_subscription_status") from exc


def _timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError, OverflowError) as exc:
        raise BillingEventInvalid("invalid_subscription_timestamp") from exc


def _object_id(value: Any, *, error_code: str) -> str:
    if isinstance(value, dict):
        value = value.get("id")
    if not isinstance(value, str) or not value:
        raise BillingEventInvalid(error_code)
    return value


def _event_scope(event: BillingEvent) -> tuple[UUID, UUID, str]:
    metadata = event.data.get("metadata") or {}
    try:
        organization_id = UUID(str(metadata["organization_id"]))
        plan_id = UUID(str(metadata["plan_id"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise BillingEventInvalid("invalid_subscription_metadata") from exc
    customer_id = _object_id(
        event.data.get("customer"),
        error_code="missing_subscription_customer",
    )
    return organization_id, plan_id, customer_id


def _validated_scope(
    session: Session,
    *,
    provider: str,
    organization_id: UUID,
    plan_id: UUID,
    customer_id: str,
) -> BillingAccount:
    if session.get(Organization, organization_id) is None:
        raise BillingEventInvalid("unknown_organization")
    if session.get(Plan, plan_id) is None:
        raise BillingEventInvalid("unknown_plan")
    account = session.exec(
        select(BillingAccount)
        .where(
            col(BillingAccount.organization_id) == organization_id,
            col(BillingAccount.provider) == provider,
        )
        .with_for_update()
    ).one_or_none()
    if account is None or not hmac.compare_digest(account.customer_id, customer_id):
        raise BillingEventInvalid("customer_mapping_mismatch")
    return account


def _clear_pending_checkout(account: BillingAccount) -> None:
    account.pending_checkout_id = None
    account.pending_checkout_url = None
    account.pending_checkout_plan_id = None
    account.pending_checkout_key_hash = None
    account.pending_checkout_created_at = None


def _claim_event(
    session: Session,
    *,
    provider: str,
    event: BillingEvent,
    payload_hash: str,
) -> tuple[WebhookEvent, bool]:
    event_row = session.exec(
        select(WebhookEvent)
        .where(
            col(WebhookEvent.provider) == provider,
            col(WebhookEvent.external_id) == event.external_id,
        )
        .with_for_update()
    ).one_or_none()
    if event_row is None:
        candidate = WebhookEvent(
            provider=provider,
            external_id=event.external_id,
            event_type=event.event_type,
            payload_hash=payload_hash,
            provider_created_at=event.created_at,
            attempts=1,
        )
        try:
            with session.begin_nested():
                session.add(candidate)
                session.flush()
            return candidate, True
        except IntegrityError:
            event_row = session.exec(
                select(WebhookEvent)
                .where(
                    col(WebhookEvent.provider) == provider,
                    col(WebhookEvent.external_id) == event.external_id,
                )
                .with_for_update()
            ).one()

    if not hmac.compare_digest(event_row.payload_hash, payload_hash):
        raise WebhookRejected("Webhook event ID was replayed with a different payload")
    if event_row.status == ProcessingStatus.SUCCEEDED:
        return event_row, False
    event_row.status = ProcessingStatus.RECEIVED
    event_row.attempts += 1
    event_row.error_code = None
    event_row.processed_at = None
    event_row.event_type = event.event_type
    event_row.provider_created_at = event.created_at
    session.add(event_row)
    return event_row, True


def _apply_checkout_event(
    session: Session,
    *,
    provider: str,
    event: BillingEvent,
) -> None:
    organization_id, plan_id, customer_id = _event_scope(event)
    account = _validated_scope(
        session,
        provider=provider,
        organization_id=organization_id,
        plan_id=plan_id,
        customer_id=customer_id,
    )
    checkout_id = _object_id(event.data.get("id"), error_code="missing_checkout_id")
    if account.pending_checkout_id in {None, checkout_id}:
        _clear_pending_checkout(account)
        session.add(account)


def _apply_subscription_event(
    session: Session,
    *,
    provider: str,
    event: BillingEvent,
) -> None:
    organization_id, plan_id, customer_id = _event_scope(event)
    account = _validated_scope(
        session,
        provider=provider,
        organization_id=organization_id,
        plan_id=plan_id,
        customer_id=customer_id,
    )
    external_subscription_id = _object_id(
        event.data.get("id"), error_code="missing_subscription_id"
    )
    status = (
        SubscriptionStatus.CANCELED
        if event.event_type == "customer.subscription.deleted"
        else _subscription_status(str(event.data.get("status", "")))
    )
    subscription = session.exec(
        select(Subscription)
        .where(
            col(Subscription.provider) == provider,
            col(Subscription.provider_subscription_id) == external_subscription_id,
        )
        .with_for_update()
    ).one_or_none()
    if subscription is not None and subscription.organization_id != organization_id:
        raise BillingEventInvalid("subscription_organization_mismatch")

    nonterminal = {
        SubscriptionStatus.TRIALING,
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.PAST_DUE,
        SubscriptionStatus.UNPAID,
    }
    if status in nonterminal:
        duplicate_filters = [
            col(Subscription.organization_id) == organization_id,
            col(Subscription.status).in_(nonterminal),
        ]
        if subscription is not None:
            duplicate_filters.append(col(Subscription.id) != subscription.id)
        duplicate = session.exec(select(Subscription).where(*duplicate_filters)).first()
        if duplicate is not None:
            raise BillingEventInvalid("active_subscription_already_exists")
    if subscription is None:
        subscription = Subscription(
            organization_id=organization_id,
            plan_id=plan_id,
            provider=provider,
            provider_subscription_id=external_subscription_id,
            status=status,
        )

    latest = subscription.latest_event_created
    if latest is not None and latest.tzinfo is None:
        latest = latest.replace(tzinfo=UTC)
    if latest is None or event.created_at > latest:
        subscription.status = status
        subscription.plan_id = plan_id
        subscription.current_period_start = _timestamp(event.data.get("current_period_start"))
        subscription.current_period_end = _timestamp(event.data.get("current_period_end"))
        subscription.latest_event_created = event.created_at
        session.add(subscription)
    _clear_pending_checkout(account)
    session.add(account)


def process_billing_event(
    session: Session,
    *,
    provider: str,
    event: BillingEvent,
    payload_hash: str,
) -> tuple[WebhookEvent, bool]:
    event_row, claimed = _claim_event(
        session,
        provider=provider,
        event=event,
        payload_hash=payload_hash,
    )
    if not claimed:
        return event_row, False
    try:
        if event.event_type == "checkout.session.completed":
            _apply_checkout_event(session, provider=provider, event=event)
        elif event.event_type in {
            "customer.subscription.created",
            "customer.subscription.updated",
            "customer.subscription.deleted",
        }:
            _apply_subscription_event(session, provider=provider, event=event)
    except BillingEventInvalid as exc:
        event_row.status = ProcessingStatus.FAILED
        event_row.error_code = exc.code
        event_row.processed_at = datetime.now(UTC)
        session.add(event_row)
        return event_row, True

    event_row.status = ProcessingStatus.SUCCEEDED
    event_row.processed_at = datetime.now(UTC)
    session.add(event_row)
    return event_row, True


def checkout_idempotency_key(organization_id: UUID, plan_id: UUID, request_key: str) -> str:
    return hashlib.sha256(f"{organization_id}:{plan_id}:{request_key}".encode()).hexdigest()


def customer_idempotency_key(provider: str, organization_id: UUID) -> str:
    return hashlib.sha256(f"{provider}:customer:{organization_id}".encode()).hexdigest()


def portal_idempotency_key(organization_id: UUID, request_key: str) -> str:
    return hashlib.sha256(f"{organization_id}:portal:{request_key}".encode()).hexdigest()
