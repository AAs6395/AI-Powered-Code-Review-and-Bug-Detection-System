"""Audit logging helper for recording security-relevant events."""

from typing import Any
from sqlalchemy.orm import Session

from app.models.entities import AuditLog
from app.security.secret_redactor import redact_secrets


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    user_id: int | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an audit log entry after redacting any accidental secret strings."""
    sanitized_details: dict[str, Any] = {}
    if details:
        for k, v in details.items():
            if isinstance(v, str):
                redacted, _ = redact_secrets(v)
                sanitized_details[k] = redacted
            else:
                sanitized_details[k] = v

    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        details_json=sanitized_details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
