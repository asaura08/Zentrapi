from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ZENTRAPI_",
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["local", "test", "staging", "production"] = "local"
    database_url: str = "sqlite:///./.runtime/zentrapi.db"
    redis_url: str | None = "redis://redis:6379/0"
    frontend_origin: AnyHttpUrl = AnyHttpUrl("http://localhost:8080")
    trusted_proxy_ips: list[str] = Field(default_factory=lambda: ["127.0.0.1"])

    auth_private_key_file: Path | None = None
    auth_public_key_file: Path | None = None
    license_private_key_file: Path | None = None
    license_public_key_file: Path | None = None
    token_issuer: str = "zentrapi"
    token_audience: str = "zentrapi-api"
    entitlement_audience: str = "zentrapi-clients"
    access_token_minutes: int = Field(default=15, gt=0, le=1_440)
    refresh_token_days: int = Field(default=7, gt=0, le=365)
    entitlement_hours: int = Field(default=24, gt=0, le=720)
    challenge_ttl_seconds: int = Field(default=300, gt=0, le=3_600)

    rate_limit_window_seconds: int = Field(default=60, gt=0, le=3_600)
    login_rate_limit: int = Field(default=10, gt=0, le=10_000)
    recovery_rate_limit: int = Field(default=5, gt=0, le=10_000)
    invitation_rate_limit: int = Field(default=20, gt=0, le=10_000)
    activation_rate_limit: int = Field(default=120, gt=0, le=100_000)
    webhook_rate_limit: int = Field(default=300, gt=0, le=100_000)

    refresh_cookie_name: str = "zentrapi_refresh"
    refresh_cookie_path: str = "/api/v1/auth"
    cookie_secure: bool | None = None

    billing_provider: Literal["fixture", "stripe"] = "fixture"
    fixture_webhook_secret: str | None = None
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None

    smtp_host: str | None = None
    smtp_port: int = Field(default=1025, gt=0, le=65_535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    smtp_use_tls: bool = False
    smtp_timeout_seconds: int = Field(default=10, gt=0, le=120)
    email_from: str = Field(
        default="no-reply@zentrapi.example",
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )

    bootstrap_admin_email: str = "admin@zentrapi.example"
    bootstrap_admin_password: str | None = None
    bootstrap_organization_slug: str = "demo"
    bootstrap_organization_name: str = "Demo Workspace"

    @property
    def is_deployed(self) -> bool:
        return self.environment in {"staging", "production"}

    @property
    def secure_cookie(self) -> bool:
        return self.cookie_secure if self.cookie_secure is not None else self.is_deployed

    @model_validator(mode="after")
    def validate_deployment(self) -> Settings:
        try:
            for value in self.trusted_proxy_ips:
                ipaddress.ip_network(value, strict=False)
        except ValueError as exc:
            raise ValueError("trusted_proxy_ips contains an invalid IP address or network") from exc
        if (self.smtp_username is None) != (self.smtp_password is None):
            raise ValueError("SMTP username and password must be configured together")
        if self.smtp_starttls and self.smtp_use_tls:
            raise ValueError("SMTP STARTTLS and implicit TLS cannot both be enabled")
        if self.is_deployed:
            if make_url(self.database_url).get_backend_name() != "postgresql":
                raise ValueError("PostgreSQL is required outside local and test environments")
            missing = [
                name
                for name, value in {
                    "redis_url": self.redis_url,
                    "auth_private_key_file": self.auth_private_key_file,
                    "auth_public_key_file": self.auth_public_key_file,
                    "license_private_key_file": self.license_private_key_file,
                    "license_public_key_file": self.license_public_key_file,
                    "smtp_host": self.smtp_host,
                }.items()
                if value is None
            ]
            if missing:
                raise ValueError(f"missing deployed settings: {', '.join(missing)}")
            if self.billing_provider == "stripe" and not (
                self.stripe_secret_key and self.stripe_webhook_secret
            ):
                raise ValueError("Stripe credentials are required for the Stripe provider")
            if self.billing_provider == "fixture":
                raise ValueError("the fixture billing provider is restricted to local and test")
            if not self.secure_cookie:
                raise ValueError("secure refresh cookies are required outside local environments")
            if self.frontend_origin.scheme != "https":
                raise ValueError("an HTTPS frontend origin is required outside local environments")
            if not (self.smtp_starttls or self.smtp_use_tls):
                raise ValueError("encrypted SMTP transport is required outside local environments")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
