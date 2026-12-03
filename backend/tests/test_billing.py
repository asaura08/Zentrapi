from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime

import pytest
from sqlmodel import Session, select

from zentrapi.models import BillingAccount, WebhookEvent

from .conftest import AppContext, authorization, login


@pytest.mark.asyncio
async def test_fixture_webhook_is_signed_and_idempotent(context: AppContext) -> None:
    authenticated = await login(context)
    auth_headers = authorization(str(authenticated["access_token"]))
    checkout_headers = {**auth_headers, "Idempotency-Key": "checkout-request-001"}
    checkout_payload = {
        "plan_id": str(context.plan.id),
        "success_url": "http://localhost:8080/billing/success",
        "cancel_url": "http://localhost:8080/billing/cancel",
    }
    checkout = await context.client.post(
        "/api/v1/billing/checkout",
        headers=checkout_headers,
        json=checkout_payload,
    )
    assert checkout.status_code == 200, checkout.text
    repeated_checkout = await context.client.post(
        "/api/v1/billing/checkout",
        headers=checkout_headers,
        json=checkout_payload,
    )
    assert repeated_checkout.status_code == 200
    assert repeated_checkout.json() == checkout.json()
    conflicting_checkout = await context.client.post(
        "/api/v1/billing/checkout",
        headers={**auth_headers, "Idempotency-Key": "different-request-002"},
        json=checkout_payload,
    )
    assert conflicting_checkout.status_code == 409
    portal = await context.client.post(
        "/api/v1/billing/portal",
        headers={**auth_headers, "Idempotency-Key": "portal-request-001"},
        json={"return_url": "http://localhost:8080/billing"},
    )
    assert portal.status_code == 200
    invalid_redirect = await context.client.post(
        "/api/v1/billing/portal",
        headers={**auth_headers, "Idempotency-Key": "portal-request-002"},
        json={"return_url": "https://attacker.example/billing"},
    )
    assert invalid_redirect.status_code == 422
    with Session(context.engine) as session:
        account = session.exec(
            select(BillingAccount).where(BillingAccount.organization_id == context.organization.id)
        ).one()
        customer_id = account.customer_id

    event_created = int(datetime.now(UTC).timestamp())
    event = {
        "id": "evt_fixture_001",
        "type": "customer.subscription.updated",
        "created": event_created,
        "data": {
            "object": {
                "id": "sub_fixture_001",
                "customer": customer_id,
                "status": "active",
                "metadata": {
                    "organization_id": str(context.organization.id),
                    "plan_id": str(context.plan.id),
                },
            }
        },
    }
    body = json.dumps(event, separators=(",", ":")).encode()
    signature = hmac.new(b"fixture-test-secret", body, hashlib.sha256).hexdigest()
    invalid = await context.client.post(
        "/api/v1/billing/webhooks/fixture",
        content=body,
        headers={"Content-Type": "application/json", "X-Zentrapi-Signature": "invalid"},
    )
    assert invalid.status_code == 400
    headers = {"Content-Type": "application/json", "X-Zentrapi-Signature": signature}
    first = await context.client.post(
        "/api/v1/billing/webhooks/fixture", content=body, headers=headers
    )
    second = await context.client.post(
        "/api/v1/billing/webhooks/fixture", content=body, headers=headers
    )
    assert first.status_code == second.status_code == 200
    assert second.json()["message"] == "Webhook already processed"

    wrong_provider = await context.client.post(
        "/api/v1/billing/webhooks/stripe", content=body, headers=headers
    )
    assert wrong_provider.status_code == 404

    subscription = await context.client.get(
        "/api/v1/billing/subscription",
        headers=auth_headers,
    )
    assert subscription.status_code == 200
    assert subscription.json()["status"] == "active"

    older = {
        **event,
        "id": "evt_fixture_older",
        "type": "customer.subscription.deleted",
        "created": event_created - 10,
    }
    older_body = json.dumps(older, separators=(",", ":")).encode()
    older_headers = {
        "Content-Type": "application/json",
        "X-Zentrapi-Signature": hmac.new(
            b"fixture-test-secret", older_body, hashlib.sha256
        ).hexdigest(),
    }
    assert (
        await context.client.post(
            "/api/v1/billing/webhooks/fixture", content=older_body, headers=older_headers
        )
    ).status_code == 200
    unchanged = await context.client.get("/api/v1/billing/subscription", headers=auth_headers)
    assert unchanged.json()["status"] == "active"

    newer = {
        **event,
        "id": "evt_fixture_newer",
        "type": "customer.subscription.deleted",
        "created": event_created + 10,
    }
    newer_body = json.dumps(newer, separators=(",", ":")).encode()
    newer_headers = {
        "Content-Type": "application/json",
        "X-Zentrapi-Signature": hmac.new(
            b"fixture-test-secret", newer_body, hashlib.sha256
        ).hexdigest(),
    }
    assert (
        await context.client.post(
            "/api/v1/billing/webhooks/fixture", content=newer_body, headers=newer_headers
        )
    ).status_code == 200
    canceled = await context.client.get("/api/v1/billing/subscription", headers=auth_headers)
    assert canceled.json()["status"] == "canceled"

    invalid_event = {
        "id": "evt_invalid_scope",
        "type": "customer.subscription.updated",
        "created": event_created + 20,
        "data": {"object": {"id": "sub_invalid", "status": "active"}},
    }
    invalid_body = json.dumps(invalid_event, separators=(",", ":")).encode()
    invalid_headers = {
        "Content-Type": "application/json",
        "X-Zentrapi-Signature": hmac.new(
            b"fixture-test-secret", invalid_body, hashlib.sha256
        ).hexdigest(),
    }
    invalid_scope = await context.client.post(
        "/api/v1/billing/webhooks/fixture",
        content=invalid_body,
        headers=invalid_headers,
    )
    assert invalid_scope.status_code == 422
    retry = await context.client.post(
        "/api/v1/billing/webhooks/fixture",
        content=invalid_body,
        headers=invalid_headers,
    )
    assert retry.status_code == 422
    with Session(context.engine) as session:
        failed = session.exec(
            select(WebhookEvent).where(WebhookEvent.external_id == "evt_invalid_scope")
        ).one()
        assert failed.error_code == "invalid_subscription_metadata"
        assert failed.attempts == 2

    changed_payload = {**invalid_event, "created": event_created + 21}
    changed_body = json.dumps(changed_payload, separators=(",", ":")).encode()
    changed_headers = {
        "Content-Type": "application/json",
        "X-Zentrapi-Signature": hmac.new(
            b"fixture-test-secret", changed_body, hashlib.sha256
        ).hexdigest(),
    }
    replay_mismatch = await context.client.post(
        "/api/v1/billing/webhooks/fixture",
        content=changed_body,
        headers=changed_headers,
    )
    assert replay_mismatch.status_code == 400
