from __future__ import annotations

from fastapi import APIRouter, Request

from ..security import public_jwk

router = APIRouter(tags=["public keys"])


@router.get("/.well-known/entitlement-jwks.json")
def entitlement_keys(request: Request) -> dict[str, list[dict[str, str]]]:
    return {"keys": [public_jwk(request.app.state.license_keys)]}
