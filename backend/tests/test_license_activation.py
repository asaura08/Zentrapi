from __future__ import annotations

import base64
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from zentrapi.security import decode_entitlement

from .conftest import AppContext, authorization, login


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _device() -> tuple[Ed25519PrivateKey, str]:
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return private, _b64url(public)


@pytest.mark.asyncio
async def test_license_creation_and_signed_device_activation(context: AppContext) -> None:
    authenticated = await login(context)
    headers = authorization(str(authenticated["access_token"]))
    created = await context.client.post(
        "/api/v1/licenses",
        headers=headers,
        json={
            "product_id": str(context.product.id),
            "plan_id": str(context.plan.id),
            "label": "Primary seat",
        },
    )
    assert created.status_code == 201, created.text
    credential = created.json()["activation_credential"]
    license_id = created.json()["license"]["id"]
    assert credential.startswith(f"znt_{license_id}.")
    assert created.json()["license"]["devices_used"] == 0

    device_private = Ed25519PrivateKey.generate()
    device_public = device_private.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    challenge = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": credential,
            "device_public_key": _b64url(device_public),
        },
    )
    assert challenge.status_code == 200, challenge.text
    challenge_data = challenge.json()
    signature = device_private.sign(challenge_data["message"].encode())
    complete = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": challenge_data["challenge_id"],
            "signature": _b64url(signature),
            "device_label": "Workstation",
        },
    )
    assert complete.status_code == 200, complete.text
    claims = decode_entitlement(
        context.settings,
        context.app.state.license_keys,
        complete.json()["entitlement"],
    )
    assert claims["sub"] == license_id
    assert claims["entitlements"] == {"updates": True}

    replay = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": challenge_data["challenge_id"],
            "signature": _b64url(signature),
        },
    )
    assert replay.status_code == 410
    detail = await context.client.get(f"/api/v1/licenses/{license_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["devices_used"] == 1


@pytest.mark.asyncio
async def test_activation_validation_device_limit_refresh_and_deactivation(
    context: AppContext,
) -> None:
    authenticated = await login(context)
    headers = authorization(str(authenticated["access_token"]))
    created = await context.client.post(
        "/api/v1/licenses",
        headers=headers,
        json={
            "product_id": str(context.product.id),
            "plan_id": str(context.plan.id),
            "label": "Single device",
            "max_devices": 1,
        },
    )
    credential = created.json()["activation_credential"]
    license_id = created.json()["license"]["id"]
    first_private, first_public = _device()
    second_private, second_public = _device()

    malformed_key = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": credential,
            "device_public_key": "not-an-ed25519-key" * 3,
        },
    )
    assert malformed_key.status_code == 422
    missing_credential = await context.client.post(
        "/api/v1/activations/challenge",
        json={"purpose": "activate", "device_public_key": first_public},
    )
    assert missing_credential.status_code == 422
    invalid_credential = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": f"znt_{license_id}.wrong-secret",
            "device_public_key": first_public,
        },
    )
    assert invalid_credential.status_code == 401

    challenge = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": credential,
            "device_public_key": first_public,
        },
    )
    challenge_data = challenge.json()
    invalid_signature = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": challenge_data["challenge_id"],
            "signature": _b64url(second_private.sign(challenge_data["message"].encode())),
        },
    )
    assert invalid_signature.status_code == 401

    challenge = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": credential,
            "device_public_key": first_public,
        },
    )
    challenge_data = challenge.json()
    activated = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": challenge_data["challenge_id"],
            "signature": _b64url(first_private.sign(challenge_data["message"].encode())),
        },
    )
    assert activated.status_code == 200
    activation_id = activated.json()["activation_id"]

    second_challenge = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": credential,
            "device_public_key": second_public,
        },
    )
    second_data = second_challenge.json()
    limit = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": second_data["challenge_id"],
            "signature": _b64url(second_private.sign(second_data["message"].encode())),
        },
    )
    assert limit.status_code == 409

    wrong_device = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "refresh",
            "activation_id": activation_id,
            "device_public_key": second_public,
        },
    )
    assert wrong_device.status_code == 404
    refresh_challenge = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "refresh",
            "activation_id": activation_id,
            "device_public_key": first_public,
        },
    )
    refresh_data = refresh_challenge.json()
    refreshed = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": refresh_data["challenge_id"],
            "signature": _b64url(first_private.sign(refresh_data["message"].encode())),
        },
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["entitlement"]

    deactivate_challenge = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "deactivate",
            "activation_id": activation_id,
            "device_public_key": first_public,
        },
    )
    deactivate_data = deactivate_challenge.json()
    deactivated = await context.client.post(
        "/api/v1/activations/complete",
        json={
            "challenge_id": deactivate_data["challenge_id"],
            "signature": _b64url(first_private.sign(deactivate_data["message"].encode())),
        },
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["deactivated"] is True

    activations = await context.client.get(
        f"/api/v1/licenses/{license_id}/activations", headers=headers
    )
    assert activations.status_code == 200
    assert activations.json()["items"][0]["status"] == "revoked"
    missing_revoke = await context.client.post(
        f"/api/v1/licenses/{license_id}/activations/{uuid4()}/revoke",
        headers=headers,
    )
    assert missing_revoke.status_code == 404


@pytest.mark.asyncio
async def test_license_revoke_blocks_new_activation(context: AppContext) -> None:
    authenticated = await login(context)
    headers = authorization(str(authenticated["access_token"]))
    created = await context.client.post(
        "/api/v1/licenses",
        headers=headers,
        json={"product_id": str(context.product.id), "label": "Revoked"},
    )
    credential = created.json()["activation_credential"]
    license_id = created.json()["license"]["id"]
    revoked = await context.client.post(f"/api/v1/licenses/{license_id}/revoke", headers=headers)
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    _, public = _device()
    blocked = await context.client.post(
        "/api/v1/activations/challenge",
        json={
            "purpose": "activate",
            "activation_credential": credential,
            "device_public_key": public,
        },
    )
    assert blocked.status_code == 403
