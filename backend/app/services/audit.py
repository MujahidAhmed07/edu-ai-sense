"""Audit logging helper for tracking uploads and views of student data."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def record_audit(
    db: Session,
    *,
    user_id: int | None,
    action: str,
    resource: str,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an audit log entry. Callers must never pass raw student IDs."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource=resource,
        details=json.dumps(details) if details is not None else None,
    )
    db.add(entry)
    return entry
