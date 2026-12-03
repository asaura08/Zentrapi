from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlmodel import Session, func, select
from starlette.requests import Request

from zentrapi.challenges import Challenge, MemoryChallengeStore, RedisChallengeStore
from zentrapi.config import Settings
from zentrapi.database import create_database_engine, create_schema
from zentrapi.domain import ChallengePurpose
from zentrapi.main import create_app
from zentrapi.models import Membership, Organization, Plan, Product, User
from zentrapi.rate_limits import (
    MemoryRateLimitStore,
    RedisRateLimitStore,
    client_identity,
    rate_limit_key,
    rule_for_request,
)
from zentrapi.security import (
    KeyPair,
    b64url,
    b64url_decode,
    create_access_token,
    hash_password,
    hash_token,
    load_key_pair,
    verify_password,
)
from zentrapi.services.audit import _safe_details
from zentrapi.services.billing import (
    FixtureBillingProvider,
    WebhookRejected,
    build_billing_provider,
    checkout_idempotency_key,
)
from zentrapi.services.email import (
    DevelopmentEmailSender,
    EmailDeliveryError,
    SMTPEmailSender,
    build_email_sender,
)


def _write_key_pair(directory: Path, stem: str) -> tuple[Path, Path]:
    private = Ed25519PrivateKey.generate()
    private_path = directory / f"{stem}-private.pem"
    public_path = directory / f"{stem}-public.pem"
    private_path.write_bytes(
        private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        private.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return private_path, public_path


def test_password_hash_base64_and_key_loading(tmp_path: Path) -> None:
    encoded = b64url(b"binary payload")
    assert b64url_decode(encoded) == b"binary payload"
    assert hash_token("secret") == hash_token("secret")
    password_hash = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", password_hash)
    assert not verify_password("wrong password", password_hash)
    assert not verify_password("wrong password", "not-a-valid-hash")

    private_path, public_path = _write_key_pair(tmp_path, "auth")
    settings = Settings(environment="test", redis_url=None)
    loaded = load_key_pair(settings, private_path, public_path)
    assert loaded.kid
    assert load_key_pair(settings, None, None).kid
    with pytest.raises(ValueError, match="both Ed25519"):
        load_key_pair(settings, private_path, None)
    _, other_public = _write_key_pair(tmp_path, "other")
    with pytest.raises(ValueError, match="do not match"):
        KeyPair.load(private_path, other_public)


def test_access_token_header_and_claim_validation() -> None:
    settings = Settings(environment="test", redis_url=None)
    keys = KeyPair.create()
    token = create_access_token(
        settings,
        keys,
        user_id=uuid4(),
        session_id=uuid4(),
        organization_id=None,
    )
    forged_header = jwt.encode(
        {"sub": "invalid"},
        keys.private,
        algorithm="EdDSA",
        headers={"kid": "unknown"},
    )
    from zentrapi.security import decode_access_token

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(settings, keys, forged_header)
    assert decode_access_token(settings, keys, token)["org"] is None


def test_deployed_configuration_validation(tmp_path: Path) -> None:
    auth_private, auth_public = _write_key_pair(tmp_path, "auth")
    license_private, license_public = _write_key_pair(tmp_path, "license")
    common: dict[str, Any] = {
        "environment": "production",
        "database_url": "postgresql+psycopg://db/app",
        "redis_url": "redis://cache/0",
        "frontend_origin": "https://console.zentrapi.example",
        "auth_private_key_file": auth_private,
        "auth_public_key_file": auth_public,
        "license_private_key_file": license_private,
        "license_public_key_file": license_public,
        "billing_provider": "stripe",
        "smtp_host": "smtp.zentrapi.example",
        "smtp_use_tls": True,
    }
    with pytest.raises(ValueError, match="Stripe credentials"):
        Settings(**common)
    configured = Settings(
        **common,
        stripe_secret_key="sk_test_example",
        stripe_webhook_secret="whsec_example",
    )
    assert configured.is_deployed
    assert configured.secure_cookie
    assert configured.bootstrap_admin_password is None
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings(
            **{
                **common,
                "database_url": "sqlite:///production.db",
            },
            stripe_secret_key="sk_test_example",
            stripe_webhook_secret="whsec_example",
        )
    with pytest.raises(ValueError, match="fixture billing"):
        Settings(**{**common, "billing_provider": "fixture"})
    with pytest.raises(ValueError, match="secure refresh cookies"):
        Settings(
            **common,
            stripe_secret_key="sk_test_example",
            stripe_webhook_secret="whsec_example",
            cookie_secure=False,
        )
    with pytest.raises(ValueError, match="HTTPS frontend"):
        Settings(
            **{
                **common,
                "frontend_origin": "http://console.zentrapi.example",
                "stripe_secret_key": "sk_test_example",
                "stripe_webhook_secret": "whsec_example",
            }
        )
    with pytest.raises(ValueError, match="trusted_proxy_ips"):
        Settings(environment="test", redis_url=None, trusted_proxy_ips=["not-a-network"])
    with pytest.raises(ValueError, match="configured together"):
        Settings(environment="test", redis_url=None, smtp_username="user")
    with pytest.raises(ValueError, match="cannot both"):
        Settings(environment="test", redis_url=None, smtp_starttls=True, smtp_use_tls=True)


def test_app_rejects_reused_signing_key() -> None:
    key_pair = KeyPair.create()
    with pytest.raises(ValueError, match="must be distinct"):
        create_app(
            Settings(environment="test", redis_url=None),
            auth_keys=key_pair,
            license_keys=key_pair,
        )


@pytest.mark.asyncio
async def test_challenge_serialization_and_stores(monkeypatch: pytest.MonkeyPatch) -> None:
    challenge = Challenge(
        challenge_id="challenge-id",
        nonce="nonce",
        purpose=ChallengePurpose.REFRESH,
        license_id=uuid4(),
        device_public_key="device-key",
        activation_id=uuid4(),
    )
    assert Challenge.loads(challenge.dumps()) == challenge
    memory = MemoryChallengeStore()
    await memory.put(challenge, 30)
    assert await memory.ping()
    assert await memory.pop(challenge.challenge_id) == challenge
    assert await memory.pop(challenge.challenge_id) is None

    import zentrapi.challenges as challenge_module

    clock = [100.0]
    monkeypatch.setattr(challenge_module.time, "monotonic", lambda: clock[0])
    expiring = MemoryChallengeStore()
    await expiring.put(challenge, 1)
    clock[0] = 102.0
    assert await expiring.pop(challenge.challenge_id) is None

    class FakeRedis:
        def __init__(self) -> None:
            self.value: bytes | None = None

        async def set(self, key: str, value: str, **kwargs: Any) -> bool:
            assert key.endswith(challenge.challenge_id)
            assert kwargs == {"ex": 30, "nx": True}
            self.value = value.encode()
            return True

        async def getdel(self, key: str) -> bytes | None:
            assert key.endswith(challenge.challenge_id)
            value, self.value = self.value, None
            return value

        async def ping(self) -> bool:
            return True

    fake = FakeRedis()
    redis_store = RedisChallengeStore(fake)  # type: ignore[arg-type]
    await redis_store.put(challenge, 30)
    assert await redis_store.ping()
    assert await redis_store.pop(challenge.challenge_id) == challenge
    assert await redis_store.pop(challenge.challenge_id) is None


@pytest.mark.asyncio
async def test_rate_limit_stores_rules_and_client_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    memory = MemoryRateLimitStore()
    first = await memory.consume("login:client", limit=1, window_seconds=60)
    second = await memory.consume("login:client", limit=1, window_seconds=60)
    assert first.allowed and first.remaining == 0
    assert not second.allowed and second.retry_after >= 1

    import zentrapi.rate_limits as rate_limit_module

    clock = [100.0]
    monkeypatch.setattr(rate_limit_module.time, "monotonic", lambda: clock[0])
    expiring = MemoryRateLimitStore()
    assert (await expiring.consume("key", limit=1, window_seconds=1)).allowed
    clock[0] = 102.0
    assert (await expiring.consume("key", limit=1, window_seconds=1)).allowed

    class FakeRedis:
        async def eval(self, *args: Any) -> list[int]:
            assert args[1] == 1
            return [2, 17]

    redis_store = RedisRateLimitStore(FakeRedis())  # type: ignore[arg-type]
    redis_decision = await redis_store.consume("login:client", limit=1, window_seconds=60)
    assert not redis_decision.allowed
    assert redis_decision.retry_after == 17

    class InvalidRedis:
        async def eval(self, *args: Any) -> str:
            return "invalid"

    with pytest.raises(RuntimeError, match="invalid rate-limit"):
        await RedisRateLimitStore(InvalidRedis()).consume(  # type: ignore[arg-type]
            "login:client", limit=1, window_seconds=60
        )

    settings = Settings(environment="test", redis_url=None, trusted_proxy_ips=["127.0.0.0/8"])
    scope = {
        "type": "http",
        "method": "POST",
        "scheme": "http",
        "path": "/api/v1/auth/login",
        "raw_path": b"/api/v1/auth/login",
        "query_string": b"",
        "headers": [(b"x-forwarded-for", b"198.51.100.9")],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }
    request = Request(scope)
    rule = rule_for_request(request, settings)
    assert rule is not None and rule.name == "login"
    assert rate_limit_key(request, settings, rule).startswith("login:")
    assert client_identity(request, settings) != client_identity(
        Request({**scope, "headers": [(b"x-forwarded-for", b"198.51.100.10")]}),
        settings,
    )
    assert rule_for_request(Request({**scope, "method": "GET"}), settings) is None


def test_audit_detail_allowlist_rejects_sensitive_or_invalid_values() -> None:
    assert _safe_details("member.invited", {"role": "viewer"}) == {"role": "viewer"}
    assert _safe_details("unknown", None) == {}
    with pytest.raises(ValueError, match="not allowed"):
        _safe_details("member.invited", {"email": "private@zentrapi.example"})
    with pytest.raises(ValueError, match="too long"):
        _safe_details("member.invited", {"role": "x" * 257})
    with pytest.raises(ValueError, match="unsupported"):
        _safe_details("profile.updated", {"fields": [{"nested": "value"}]})


def test_fixture_billing_provider_and_factory() -> None:
    provider = FixtureBillingProvider("fixture-secret")
    organization_id = uuid4()
    customer_id = provider.create_customer(
        organization_id=organization_id,
        organization_name="Acme",
        email="owner@zentrapi.example",
        idempotency_key="customer-key",
    )
    assert customer_id.endswith(organization_id.hex)
    plan = Plan(product_id=uuid4(), slug="pro", name="Pro")
    checkout = provider.create_checkout(
        organization_id=organization_id,
        customer_id=customer_id,
        plan=plan,
        success_url="https://console.zentrapi.example/success",
        cancel_url="https://console.zentrapi.example/cancel",
        idempotency_key="checkout-key",
    )
    assert checkout.checkout_session_id == "fixture_checkout-key"
    portal = provider.create_portal(
        customer_id=customer_id,
        return_url="https://console.zentrapi.example/billing",
        idempotency_key="portal-key",
    )
    assert portal.portal_session_id == "fixture_portal_portal-key"
    with pytest.raises(WebhookRejected, match="not configured"):
        FixtureBillingProvider(None).verify_webhook(b"{}", None)
    with pytest.raises(WebhookRejected, match="invalid"):
        provider.verify_webhook(b"not-json", "invalid")
    assert (
        build_billing_provider(
            "fixture",
            fixture_secret="fixture-secret",
            stripe_secret_key=None,
            stripe_webhook_secret=None,
        ).name
        == "fixture"
    )
    with pytest.raises(ValueError, match="incomplete"):
        build_billing_provider(
            "stripe",
            fixture_secret=None,
            stripe_secret_key=None,
            stripe_webhook_secret=None,
        )
    assert checkout_idempotency_key(organization_id, plan.id, "key") == checkout_idempotency_key(
        organization_id, plan.id, "key"
    )


def test_email_sender_builds_and_delivers_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    development = build_email_sender(Settings(environment="test", redis_url=None))
    assert isinstance(development, DevelopmentEmailSender)
    development.send_password_reset("user@zentrapi.example", "http://localhost/reset")
    development.send_invitation(
        "user@zentrapi.example", "Acme", "viewer", "http://localhost/invite"
    )
    with pytest.raises(ValueError, match="SMTP host"):
        SMTPEmailSender(Settings(environment="test", redis_url=None))

    sent: list[Any] = []

    class FakeSMTP:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.actions: list[str] = []

        def __enter__(self) -> FakeSMTP:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def ehlo(self) -> None:
            self.actions.append("ehlo")

        def starttls(self, **kwargs: Any) -> None:
            self.actions.append("starttls")

        def login(self, username: str, password: str) -> None:
            assert (username, password) == ("smtp-user", "smtp-password")
            self.actions.append("login")

        def send_message(self, message: Any) -> None:
            sent.append(message)

    import zentrapi.services.email as email_module

    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    sender = SMTPEmailSender(
        Settings(
            environment="test",
            redis_url=None,
            smtp_host="smtp.zentrapi.example",
            smtp_username="smtp-user",
            smtp_password="smtp-password",
            smtp_starttls=True,
        )
    )
    sender.send_password_reset(
        "user@zentrapi.example", "http://localhost:8080/reset-password#token=redacted"
    )
    sender.send_invitation(
        "member@zentrapi.example",
        "Acme",
        "viewer",
        "http://localhost:8080/invite#token=redacted",
    )
    assert [message["Subject"] for message in sent] == [
        "Reset your Zentrapi password",
        "Join Acme on Zentrapi",
    ]

    def fail_smtp(*args: Any, **kwargs: Any) -> None:
        raise OSError("unavailable")

    monkeypatch.setattr(email_module.smtplib, "SMTP", fail_smtp)
    failing = SMTPEmailSender(
        Settings(environment="test", redis_url=None, smtp_host="smtp.zentrapi.example")
    )
    with pytest.raises(EmailDeliveryError, match="delivery failed"):
        failing.send_password_reset("user@zentrapi.example", "http://localhost/reset")


def test_database_schema_and_seed_are_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "seed.db"
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{database_path}",
        redis_url=None,
        bootstrap_admin_email="seed-owner@zentrapi.example",
        bootstrap_admin_password="seed correct horse battery staple",
        bootstrap_organization_slug="seed",
        bootstrap_organization_name="Seed Workspace",
    )
    engine = create_database_engine(settings.database_url)
    create_schema(engine)
    engine.dispose()

    import zentrapi.seed as seed_module

    monkeypatch.setattr(seed_module, "get_settings", lambda: settings)
    seed_module.seed()
    seed_module.seed()
    engine = create_database_engine(settings.database_url)
    with Session(engine) as session:
        assert session.exec(select(func.count()).select_from(User)).one() == 4
        assert session.exec(select(func.count()).select_from(Organization)).one() == 2
        assert session.exec(select(func.count()).select_from(Membership)).one() == 5
        assert session.exec(select(func.count()).select_from(Product)).one() == 2
        assert session.exec(select(func.count()).select_from(Plan)).one() == 3
    engine.dispose()
