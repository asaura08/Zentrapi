from __future__ import annotations

import json
import time
from collections.abc import Awaitable
from dataclasses import asdict, dataclass
from typing import Protocol, cast
from uuid import UUID

from redis.asyncio import Redis

from .domain import ChallengePurpose


@dataclass(frozen=True)
class Challenge:
    challenge_id: str
    nonce: str
    purpose: ChallengePurpose
    license_id: UUID
    device_public_key: str
    activation_id: UUID | None = None

    def dumps(self) -> str:
        payload = asdict(self)
        payload["purpose"] = self.purpose.value
        payload["license_id"] = str(self.license_id)
        payload["activation_id"] = str(self.activation_id) if self.activation_id else None
        return json.dumps(payload, separators=(",", ":"))

    @classmethod
    def loads(cls, payload: str) -> Challenge:
        raw = json.loads(payload)
        return cls(
            challenge_id=raw["challenge_id"],
            nonce=raw["nonce"],
            purpose=ChallengePurpose(raw["purpose"]),
            license_id=UUID(raw["license_id"]),
            device_public_key=raw["device_public_key"],
            activation_id=UUID(raw["activation_id"]) if raw.get("activation_id") else None,
        )


class ChallengeStore(Protocol):
    async def put(self, challenge: Challenge, ttl_seconds: int) -> None: ...

    async def pop(self, challenge_id: str) -> Challenge | None: ...

    async def ping(self) -> bool: ...


class RedisChallengeStore:
    def __init__(self, redis: Redis, prefix: str = "zentrapi:challenge:") -> None:
        self.redis = redis
        self.prefix = prefix

    async def put(self, challenge: Challenge, ttl_seconds: int) -> None:
        await self.redis.set(
            f"{self.prefix}{challenge.challenge_id}",
            challenge.dumps(),
            ex=ttl_seconds,
            nx=True,
        )

    async def pop(self, challenge_id: str) -> Challenge | None:
        payload = await self.redis.getdel(f"{self.prefix}{challenge_id}")
        if payload is None:
            return None
        if isinstance(payload, bytes):
            payload = payload.decode("utf-8")
        return Challenge.loads(payload)

    async def ping(self) -> bool:
        result = await cast(Awaitable[bool], self.redis.ping())
        return bool(result)


class MemoryChallengeStore:
    def __init__(self) -> None:
        self.items: dict[str, tuple[Challenge, float]] = {}

    async def put(self, challenge: Challenge, ttl_seconds: int) -> None:
        self.items[challenge.challenge_id] = (
            challenge,
            time.monotonic() + ttl_seconds,
        )

    async def pop(self, challenge_id: str) -> Challenge | None:
        item = self.items.pop(challenge_id, None)
        if item is None:
            return None
        challenge, expires_at = item
        return challenge if expires_at > time.monotonic() else None

    async def ping(self) -> bool:
        return True
