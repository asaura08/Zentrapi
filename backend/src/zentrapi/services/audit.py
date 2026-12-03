from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlmodel import Session

from ..models import AuditEvent

_ALLOWED_DETAIL_FIELDS: dict[str, frozenset[str]] = {
    "activation.activated": frozenset({"device_key_hash"}),
    "activation.deactivated": frozenset({"device_key_hash"}),
    "activation.refreshed": frozenset({"device_key_hash"}),
    "billing.checkout_created": frozenset({"provider"}),
    "billing.portal_created": frozenset({"provider"}),
    "license.created": frozenset({"max_devices", "product_id"}),
    "member.invited": frozenset({"role"}),
    "member.role_updated": frozenset({"role"}),
    "profile.updated": frozenset({"fields"}),
}


def _safe_details(action: str, details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    allowed = _ALLOWED_DETAIL_FIELDS.get(action, frozenset())
    unexpected = set(details).difference(allowed)
    if unexpected:
        fields = ", ".join(sorted(unexpected))
        raise ValueError(f"audit details are not allowed for {action}: {fields}")
    safe: dict[str, Any] = {}
    for key, value in details.items():
        if isinstance(value, str):
            if len(value) > 256:
                raise ValueError(f"audit detail is too long: {key}")
            safe[key] = value
        elif isinstance(value, (bool, int)):
            safe[key] = value
        elif isinstance(value, list) and all(
            isinstance(item, str) and len(item) <= 120 for item in value
        ):
            safe[key] = list(value)
        else:
            raise ValueError(f"audit detail has an unsupported value: {key}")
    return safe


def record_audit(
    session: Session,
    *,
    action: str,
    resource_type: str,
    organization_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    resource_id: UUID | str | None = None,
    request_id: str | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        request_id=request_id,
        outcome=outcome,
        details=_safe_details(action, details),
    )
    session.add(event)
    return event
