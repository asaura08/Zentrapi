from __future__ import annotations

import asyncio
import os
import socket
import threading
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine
from uvicorn import Config, Server

from zentrapi.challenges import MemoryChallengeStore
from zentrapi.config import Settings, get_settings
from zentrapi.database import create_schema
from zentrapi.domain import Role
from zentrapi.main import create_app
from zentrapi.models import Membership, Organization, Plan, Product, User
from zentrapi.security import KeyPair, hash_password


@dataclass(frozen=True)
class AppContext:
    client: AsyncClient
    app: FastAPI
    engine: Engine
    settings: Settings
    user: User
    organization: Organization
    product: Product
    plan: Plan
    password: str


@pytest.fixture(autouse=True)
def isolate_settings_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep settings tests independent from developer and CI environments."""
    for name in tuple(os.environ):
        if name.startswith("ZENTRAPI_"):
            monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def context() -> AsyncIterator[AppContext]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    create_schema(engine)
    password = "correct horse battery staple"
    with Session(engine) as session:
        user = User(
            email="owner@zentrapi.example",
            password_hash=hash_password(password),
            is_platform_admin=True,
        )
        organization = Organization(slug="acme", name="Acme")
        product = Product(slug="desktop-client", name="Desktop Client")
        session.add(user)
        session.add(organization)
        session.add(product)
        session.flush()
        plan = Plan(
            product_id=product.id,
            slug="professional",
            name="Professional",
            max_devices=2,
            entitlements={"updates": True},
        )
        session.add(plan)
        session.add(
            Membership(
                organization_id=organization.id,
                user_id=user.id,
                role=Role.TENANT_ADMIN,
            )
        )
        session.commit()
        session.refresh(user)
        session.refresh(organization)
        session.refresh(product)
        session.refresh(plan)

    settings = Settings(
        environment="test",
        database_url="sqlite://",
        redis_url=None,
        frontend_origin="http://localhost:8080",
        fixture_webhook_secret="fixture-test-secret",
        recovery_rate_limit=100,
    )
    app = create_app(
        settings,
        engine=engine,
        challenge_store=MemoryChallengeStore(),
        auth_keys=KeyPair.create(),
        license_keys=KeyPair.create(),
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    server = Server(
        Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="error",
            lifespan="off",
        )
    )
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()
    for _ in range(500):
        if server.started:
            break
        if not server_thread.is_alive():
            raise RuntimeError("test API server stopped during startup")
        await asyncio.sleep(0.01)
    else:
        raise RuntimeError("test API server did not start")

    try:
        async with AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            yield AppContext(
                client=client,
                app=app,
                engine=engine,
                settings=settings,
                user=user,
                organization=organization,
                product=product,
                plan=plan,
                password=password,
            )
    finally:
        server.should_exit = True
        server_thread.join(timeout=5)
        if server_thread.is_alive():
            raise RuntimeError("test API server did not stop")
        engine.dispose()


async def login(context: AppContext) -> dict[str, object]:
    response = await context.client.post(
        "/api/v1/auth/login",
        json={"email": context.user.email, "password": context.password},
    )
    assert response.status_code == 200, response.text
    return response.json()


def authorization(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
