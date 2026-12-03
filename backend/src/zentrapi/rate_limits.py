from __future__ import annotations

import hashlib
import ipaddress
import time
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any, Protocol, cast

from fastapi import Request
from redis.asyncio import Redis

from .config import Settings


@dataclass(frozen=True)
class RateLimitRule:
    name: str
    limit: int
    window_seconds: int


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int


class RateLimitStore(Protocol):
    async def consume(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision: ...


_FIXED_WINDOW_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {current, ttl}
"""


class RedisRateLimitStore:
    def __init__(self, redis: Redis, prefix: str = "zentrapi:rate:") -> None:
        self.redis = redis
        self.prefix = prefix

    async def consume(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        result = await cast(
            Awaitable[Any],
            self.redis.eval(
                _FIXED_WINDOW_SCRIPT,
                1,
                f"{self.prefix}{key}",
                window_seconds,
            ),
        )
        if not isinstance(result, (list, tuple)) or len(result) != 2:
            raise RuntimeError("Redis returned an invalid rate-limit result")
        count = int(result[0])
        ttl = max(1, int(result[1]))
        return RateLimitDecision(
            allowed=count <= limit,
            limit=limit,
            remaining=max(0, limit - count),
            retry_after=ttl,
        )


@dataclass
class _MemoryWindow:
    count: int
    expires_at: float


class MemoryRateLimitStore:
    def __init__(self) -> None:
        self.windows: dict[str, _MemoryWindow] = {}

    async def consume(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        now = time.monotonic()
        window = self.windows.get(key)
        if window is None or window.expires_at <= now:
            window = _MemoryWindow(count=0, expires_at=now + window_seconds)
            self.windows[key] = window
        window.count += 1
        retry_after = max(1, int(window.expires_at - now + 0.999))
        return RateLimitDecision(
            allowed=window.count <= limit,
            limit=limit,
            remaining=max(0, limit - window.count),
            retry_after=retry_after,
        )


def rule_for_request(request: Request, settings: Settings) -> RateLimitRule | None:
    if request.method != "POST":
        return None
    path = request.url.path
    window = settings.rate_limit_window_seconds
    if path == "/api/v1/auth/login":
        return RateLimitRule("login", settings.login_rate_limit, window)
    if path in {"/api/v1/auth/password/forgot", "/api/v1/auth/password/reset"}:
        return RateLimitRule("recovery", settings.recovery_rate_limit, window)
    if path == "/api/v1/members/invitations":
        return RateLimitRule("invitation", settings.invitation_rate_limit, window)
    if path in {"/api/v1/activations/challenge", "/api/v1/activations/complete"}:
        return RateLimitRule("activation", settings.activation_rate_limit, window)
    if path.startswith("/api/v1/billing/webhooks/"):
        return RateLimitRule("webhook", settings.webhook_rate_limit, window)
    return None


def _trusted_networks(
    settings: Settings,
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    return tuple(ipaddress.ip_network(value, strict=False) for value in settings.trusted_proxy_ips)


def client_identity(request: Request, settings: Settings) -> str:
    direct_host = request.client.host if request.client is not None else "unknown"
    effective_host = direct_host
    try:
        direct_ip = ipaddress.ip_address(direct_host)
    except ValueError:
        direct_ip = None
    if direct_ip is not None and any(
        direct_ip in network for network in _trusted_networks(settings)
    ):
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            candidate = forwarded.split(",", 1)[0].strip()
            try:
                effective_host = str(ipaddress.ip_address(candidate))
            except ValueError:
                effective_host = direct_host
    digest = hashlib.sha256(effective_host.encode("utf-8")).hexdigest()[:32]
    return digest


def rate_limit_key(request: Request, settings: Settings, rule: RateLimitRule) -> str:
    return f"{rule.name}:{client_identity(request, settings)}"
