"""审计日志服务。敏感正文按配置脱敏。"""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import mask_sensitive
from app.models import AuditLog

# 需要脱敏正文的动作
SENSITIVE_ACTIONS = {
    "health_assessment", "diet_plan", "policy_qa", "chat",
    "notification_content", "alert_review",
}


def write_audit(
    session: Session,
    *,
    org_id: str | None,
    user_id: str | None,
    action: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    detail: dict[str, Any] | None = None,
    ip: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    masked_detail = dict(detail or {})
    if action in SENSITIVE_ACTIONS:
        for key in ("content", "question", "answer", "summary", "narrative", "message"):
            if key in masked_detail and isinstance(masked_detail[key], str):
                masked_detail[key] = mask_sensitive(masked_detail[key])
    entry = AuditLog(
        org_id=org_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=masked_detail,
        ip=ip,
        request_id=request_id,
    )
    session.add(entry)
    session.flush()
    return entry
