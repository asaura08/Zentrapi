from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from .config import Settings

password_hasher = PasswordHasher()


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_device_key(public_key: bytes) -> str:
    return hashlib.sha256(public_key).hexdigest()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def random_token() -> str:
    return secrets.token_urlsafe(32)


def _read_private(path: Path) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"{path} does not contain an Ed25519 private key")
    return key


def _read_public(path: Path) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError(f"{path} does not contain an Ed25519 public key")
    return key


@dataclass(frozen=True)
class KeyPair:
    private: Ed25519PrivateKey
    public: Ed25519PublicKey
    kid: str

    @classmethod
    def create(cls) -> KeyPair:
        private = Ed25519PrivateKey.generate()
        public = private.public_key()
        return cls(private=private, public=public, kid=key_id(public))

    @classmethod
    def load(cls, private_path: Path, public_path: Path) -> KeyPair:
        private = _read_private(private_path)
        public = _read_public(public_path)
        derived = private.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        configured = public.public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        if not secrets.compare_digest(derived, configured):
            raise ValueError("private and public Ed25519 keys do not match")
        return cls(private=private, public=public, kid=key_id(public))


def key_id(public_key: Ed25519PublicKey) -> str:
    raw = public_key.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return b64url(hashlib.sha256(raw).digest()[:12])


def load_key_pair(
    settings: Settings,
    private_path: Path | None,
    public_path: Path | None,
) -> KeyPair:
    if private_path and public_path:
        return KeyPair.load(private_path, public_path)
    if private_path or public_path:
        raise ValueError("both Ed25519 key files must be configured")
    if settings.is_deployed:
        raise ValueError("deployed environments require external Ed25519 keys")
    return KeyPair.create()


def create_access_token(
    settings: Settings,
    key_pair: KeyPair,
    *,
    user_id: UUID,
    session_id: UUID,
    organization_id: UUID | None,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "iss": settings.token_issuer,
        "aud": settings.token_audience,
        "sub": str(user_id),
        "sid": str(session_id),
        "org": str(organization_id) if organization_id else None,
        "jti": str(uuid4()),
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(
        payload,
        key_pair.private,
        algorithm="EdDSA",
        headers={"kid": key_pair.kid, "typ": "JWT"},
    )


def decode_access_token(settings: Settings, key_pair: KeyPair, token: str) -> dict[str, Any]:
    header = jwt.get_unverified_header(token)
    if header.get("kid") != key_pair.kid:
        raise jwt.InvalidTokenError("unknown signing key")
    return jwt.decode(
        token,
        key_pair.public,
        algorithms=["EdDSA"],
        issuer=settings.token_issuer,
        audience=settings.token_audience,
        options={"require": ["iss", "aud", "sub", "sid", "jti", "iat", "nbf", "exp"]},
    )


def create_entitlement(
    settings: Settings,
    key_pair: KeyPair,
    *,
    license_id: UUID,
    organization_id: UUID,
    product_id: UUID,
    device_key_hash: str,
    entitlements: dict[str, Any],
    revision: int,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "iss": settings.token_issuer,
        "aud": settings.entitlement_audience,
        "sub": str(license_id),
        "org": str(organization_id),
        "product": str(product_id),
        "device": device_key_hash,
        "entitlements": entitlements,
        "revision": revision,
        "jti": str(uuid4()),
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(hours=settings.entitlement_hours),
    }
    return jwt.encode(
        payload,
        key_pair.private,
        algorithm="EdDSA",
        headers={"kid": key_pair.kid, "typ": "zentrapi+license"},
    )


def decode_entitlement(settings: Settings, key_pair: KeyPair, token: str) -> dict[str, Any]:
    header = jwt.get_unverified_header(token)
    if header.get("kid") != key_pair.kid or header.get("typ") != "zentrapi+license":
        raise jwt.InvalidTokenError("invalid entitlement header")
    return jwt.decode(
        token,
        key_pair.public,
        algorithms=["EdDSA"],
        issuer=settings.token_issuer,
        audience=settings.entitlement_audience,
        options={"require": ["iss", "aud", "sub", "device", "revision", "exp"]},
    )


def public_jwk(key_pair: KeyPair) -> dict[str, str]:
    raw = key_pair.public.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return {
        "kty": "OKP",
        "crv": "Ed25519",
        "use": "sig",
        "alg": "EdDSA",
        "kid": key_pair.kid,
        "x": b64url(raw),
    }
