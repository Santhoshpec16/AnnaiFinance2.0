from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def add_audit_log(
    db: Session,
    *,
    record_type: str,
    record_id: UUID,
    action: str,
    modified_by: UUID,
    old_values: dict | None = None,
    new_values: dict | None = None,
    reason: str | None = None,
) -> AuditLog:

    audit_log = AuditLog(
        record_type=record_type,
        record_id=record_id,
        action=action,
        old_values=old_values,
        new_values=new_values,
        modified_by=modified_by,
        reason=reason,
    )

    db.add(audit_log)

    return audit_log