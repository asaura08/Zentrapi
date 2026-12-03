from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import Engine

from .challenges import ChallengeStore, MemoryChallengeStore, RedisChallengeStore
from .config import Settings, get_settings
from .database import create_database_engine
from .rate_limits import (
    MemoryRateLimitStore,
    RateLimitDecision,
    RateLimitStore,
    RedisRateLimitStore,
    rate_limit_key,
    rule_for_request,
)
from .routes import (
    activation,
    audit,
    auth,
    billing,
    catalog,
    health,
    keys,
    licenses,
    members,
    organizations,
    overview,
    profile,
)
from .security import KeyPair, load_key_pair
from .services.billing import BillingProvider, build_billing_provider
from .services.email import EmailSender, build_email_sender


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    challenge_store: ChallengeStore | None = None,
    auth_keys: KeyPair | None = None,
    license_keys: KeyPair | None = None,
    billing_provider: BillingProvider | None = None,
    rate_limit_store: RateLimitStore | None = None,
    email_sender: EmailSender | None = None,
) -> FastAPI:
    configured = settings or get_settings()
    authentication_keys = auth_keys or load_key_pair(
        configured,
        configured.auth_private_key_file,
        configured.auth_public_key_file,
    )
    entitlement_keys = license_keys or load_key_pair(
        configured,
        configured.license_private_key_file,
        configured.license_public_key_file,
    )
    if authentication_keys.kid == entitlement_keys.kid:
        raise ValueError("authentication and entitlement signing keys must be distinct")
    database_engine = engine or create_database_engine(configured.database_url)
    redis_client: Redis | None = None
    if configured.redis_url and (challenge_store is None or rate_limit_store is None):
        redis_client = Redis.from_url(configured.redis_url, decode_responses=False)
    if challenge_store is not None:
        store = challenge_store
    elif redis_client is not None:
        store = RedisChallengeStore(redis_client)
    elif configured.is_deployed:
        raise ValueError("Redis is required in deployed environments")
    else:
        store = MemoryChallengeStore()
    if rate_limit_store is not None:
        limiter = rate_limit_store
    elif redis_client is not None:
        limiter = RedisRateLimitStore(redis_client)
    elif configured.is_deployed:
        raise ValueError("Redis rate limiting is required in deployed environments")
    else:
        limiter = MemoryRateLimitStore()
    payments = billing_provider or build_billing_provider(
        configured.billing_provider,
        fixture_secret=configured.fixture_webhook_secret,
        stripe_secret_key=configured.stripe_secret_key,
        stripe_webhook_secret=configured.stripe_webhook_secret,
    )
    mailer = email_sender or build_email_sender(configured)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if redis_client is not None:
            await redis_client.aclose()
        database_engine.dispose()

    application = FastAPI(
        title="Zentrapi API",
        version="1.0.0",
        openapi_url="/api/openapi.json" if not configured.is_deployed else None,
        docs_url="/api/docs" if not configured.is_deployed else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.state.settings = configured
    application.state.engine = database_engine
    application.state.challenge_store = store
    application.state.auth_keys = authentication_keys
    application.state.license_keys = entitlement_keys
    application.state.billing_provider = payments
    application.state.rate_limit_store = limiter
    application.state.email_sender = mailer

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[str(configured.frontend_origin).rstrip("/")],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    @application.middleware("http")
    async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.request_id = str(uuid4())
        decision: RateLimitDecision | None = None
        rule = rule_for_request(request, configured)
        if rule is not None:
            try:
                decision = await limiter.consume(
                    rate_limit_key(request, configured, rule),
                    limit=rule.limit,
                    window_seconds=rule.window_seconds,
                )
            except Exception:
                if configured.is_deployed:
                    response = JSONResponse(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        content={"detail": "Rate limit service unavailable"},
                        headers={"Retry-After": "1"},
                    )
                else:
                    response = await call_next(request)
            else:
                if decision.allowed:
                    response = await call_next(request)
                else:
                    response = JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        content={"detail": "Too many requests"},
                        headers={"Retry-After": str(decision.retry_after)},
                    )
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        if decision is not None:
            response.headers["RateLimit-Limit"] = str(decision.limit)
            response.headers["RateLimit-Remaining"] = str(decision.remaining)
            response.headers["RateLimit-Reset"] = str(decision.retry_after)
        return response

    api_prefix = "/api/v1"
    application.include_router(auth.router, prefix=api_prefix)
    application.include_router(profile.router, prefix=api_prefix)
    application.include_router(organizations.router, prefix=api_prefix)
    application.include_router(members.router, prefix=api_prefix)
    application.include_router(catalog.router, prefix=api_prefix)
    application.include_router(licenses.router, prefix=api_prefix)
    application.include_router(activation.router, prefix=api_prefix)
    application.include_router(billing.router, prefix=api_prefix)
    application.include_router(audit.router, prefix=api_prefix)
    application.include_router(overview.router, prefix=api_prefix)
    application.include_router(keys.router, prefix=api_prefix)
    application.include_router(health.router)
    return application


app = create_app()
