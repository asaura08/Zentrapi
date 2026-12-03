from __future__ import annotations

from uuid import uuid4

import jwt
import pytest

from zentrapi.config import Settings
from zentrapi.security import (
    KeyPair,
    create_access_token,
    create_entitlement,
    decode_access_token,
    decode_entitlement,
    public_jwk,
)


def test_access_and_entitlement_tokens_are_ed25519_signed() -> None:
    settings = Settings(environment="test", redis_url=None)
    auth_keys = KeyPair.create()
    license_keys = KeyPair.create()
    user_id = uuid4()
    session_id = uuid4()
    organization_id = uuid4()
    access = create_access_token(
        settings,
        auth_keys,
        user_id=user_id,
        session_id=session_id,
        organization_id=organization_id,
    )
    access_claims = decode_access_token(settings, auth_keys, access)
    assert access_claims["sub"] == str(user_id)
    assert access_claims["org"] == str(organization_id)

    entitlement = create_entitlement(
        settings,
        license_keys,
        license_id=uuid4(),
        organization_id=organization_id,
        product_id=uuid4(),
        device_key_hash="a" * 64,
        entitlements={"updates": True},
        revision=3,
    )
    entitlement_claims = decode_entitlement(settings, license_keys, entitlement)
    assert entitlement_claims["revision"] == 3
    assert entitlement_claims["entitlements"] == {"updates": True}
    assert public_jwk(license_keys)["kty"] == "OKP"


def test_wrong_signing_key_is_rejected() -> None:
    settings = Settings(environment="test", redis_url=None)
    token = create_access_token(
        settings,
        KeyPair.create(),
        user_id=uuid4(),
        session_id=uuid4(),
        organization_id=None,
    )
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(settings, KeyPair.create(), token)


def test_production_settings_fail_closed_without_keys() -> None:
    with pytest.raises(ValueError, match="missing deployed settings"):
        Settings(environment="production", database_url="postgresql+psycopg://db/app")
