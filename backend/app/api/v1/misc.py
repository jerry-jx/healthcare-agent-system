"""Admin / Feedback / Ops API。"""
from __future__ import annotations

from typing import Annotated

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, get_db, require_admin, require_roles, require_staff
from app.core.errors import ConflictError, NotFound, ValidationError
from app.core.metrics import HTTP_REQUESTS, HTTP_LATENCY
from app.models import (
    ALERT_STATUS,
    AuditLog,
    Feedback,
    RiskRuleVersion,
    ROLES,
    User,
)
from app.schemas.business import (
    FeedbackIn,
    FeedbackOut,
    RuleVersionIn,
    RuleVersionOut,
    UserCreate,
    UserOut,
)
from app.schemas.common import PageData, PageMeta
from app.core.security import hash_password
from app.services.audit_service import write_audit

# 类型别名（兼容 from __future__ import annotations 的字符串注解解析）
ElderManagerUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "CAREGIVER", "PLATFORM_ADMIN"))]
ReviewerUser = Annotated[User, Depends(require_roles("CAREGIVER", "ORG_ADMIN", "PLATFORM_ADMIN"))]
OrgAdminUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "PLATFORM_ADMIN"))]
AuditReaderUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "PLATFORM_ADMIN", "AUDITOR"))]
StaffUser = Annotated[User, Depends(require_staff)]
AdminOnlyUser = Annotated[User, Depends(require_admin)]

router = APIRouter()


# ---------- Feedback ----------
@router.post("/feedback", response_model=FeedbackOut)
def submit_feedback(body: FeedbackIn, user: CurrentUser, db: Session = Depends(get_db)):
    fb = Feedback(
        org_id=user.org_id,
        user_id=user.id,
        target_type=body.target_type,
        target_id=body.target_id,
        action=body.action,
        score=body.score,
        comment=body.comment,
    )
    db.add(fb)
    db.flush()
    write_audit(db, org_id=user.org_id, user_id=user.id, action="feedback_submitted",
                resource_type=body.target_type, resource_id=body.target_id,
                detail={"action": body.action, "score": body.score})
    return FeedbackOut.model_validate(fb, from_attributes=True)


@router.get("/feedback", response_model=PageData[FeedbackOut])
def list_feedback(
    user: CurrentUser,
    db: Session = Depends(get_db),
    target_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(Feedback).where(Feedback.org_id == user.org_id)
    if target_id:
        stmt = stmt.where(Feedback.target_id == target_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Feedback.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=[FeedbackOut.model_validate(r, from_attributes=True) for r in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


# ---------- Admin: 用户管理 ----------
@router.get("/admin/users", response_model=list[UserOut])
def list_users(
    user: AdminOnlyUser,
    db: Session = Depends(get_db),
):
    org_scope = None if user.role == "PLATFORM_ADMIN" else user.org_id
    stmt = select(User)
    if org_scope:
        stmt = stmt.where(User.org_id == org_scope)
    rows = db.scalars(stmt.order_by(User.created_at.desc())).all()
    return [UserOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/admin/users", response_model=UserOut)
def create_user(
    user: AdminOnlyUser,
    body: UserCreate,
    db: Session = Depends(get_db),
):
    if body.role not in ROLES:
        raise ValidationError(f"角色取值非法，允许: {', '.join(ROLES)}")
    if user.role == "ORG_ADMIN" and body.role in ("PLATFORM_ADMIN",):
        raise ValidationError("机构管理员不能创建平台管理员")
    dup = db.scalar(select(User).where(User.username == body.username))
    if dup is not None:
        raise ConflictError(f"用户名 {body.username} 已存在")
    new_user = User(
        org_id=user.org_id,
        username=body.username,
        display_name=body.display_name,
        role=body.role,
        password_hash=hash_password(body.password),
        must_change_password=body.must_change_password,
    )
    db.add(new_user)
    db.flush()
    write_audit(db, org_id=user.org_id, user_id=user.id, action="user_created",
                resource_type="user", resource_id=new_user.id,
                detail={"username": new_user.username, "role": new_user.role})
    return UserOut.model_validate(new_user, from_attributes=True)


@router.post("/admin/users/{user_id}/toggle-active")
def toggle_user_active(
    user: AdminOnlyUser,
    user_id: str,
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None or (user.role != "PLATFORM_ADMIN" and target.org_id != user.org_id):
        raise NotFound("用户不存在")
    if target.id == user.id:
        raise ValidationError("不能停用自己")
    target.is_active = not target.is_active
    write_audit(db, org_id=user.org_id, user_id=user.id, action="user_toggled",
                resource_type="user", resource_id=user_id,
                detail={"is_active": target.is_active})
    return {"code": "OK", "data": {"is_active": target.is_active}}


# ---------- Admin: 风险规则版本 ----------
@router.get("/admin/rule-versions", response_model=list[RuleVersionOut])
def list_rule_versions(user: AdminOnlyUser, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(RiskRuleVersion)
        .where(RiskRuleVersion.org_id == user.org_id)
        .order_by(RiskRuleVersion.version_no.desc())
    ).all()
    return [RuleVersionOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/admin/rule-versions", response_model=RuleVersionOut)
def create_rule_version(
    user: AdminOnlyUser,
    body: RuleVersionIn,
    db: Session = Depends(get_db),
):
    from app.services.risk_engine import ContextRule, MetricRule, RuleSet, SymptomRule

    # 规则结构校验（保存前验证可加载）
    try:
        RuleSet(
            version_no=body.version_no,
            metric_rules=[MetricRule(**r) for r in body.rules.get("metric_rules", [])],
            symptom_rules=[SymptomRule(**r) for r in body.rules.get("symptom_rules", [])],
            context_rules=[ContextRule(**r) for r in body.rules.get("context_rules", [])],
            danger_keywords=body.rules.get("danger_keywords", []),
            danger_message=body.rules.get("danger_message", "危险症状提示"),
        )
    except Exception as exc:  # noqa: BLE001
        raise ValidationError(f"规则结构校验失败: {type(exc).__name__}: {exc}") from exc

    dup = db.scalar(
        select(RiskRuleVersion).where(
            RiskRuleVersion.org_id == user.org_id,
            RiskRuleVersion.version_no == body.version_no,
        )
    )
    if dup is not None:
        raise ConflictError(f"规则版本 {body.version_no} 已存在")
    remark = body.remark or "仅用于软件演示，非临床标准。"
    rv = RiskRuleVersion(
        org_id=user.org_id,
        version_no=body.version_no,
        rules=body.rules,
        status="draft",
        remark=remark,
        created_by=user.id,
    )
    if body.activate:
        # 旧 active 版本全部废弃
        for old in db.scalars(
            select(RiskRuleVersion).where(
                RiskRuleVersion.org_id == user.org_id, RiskRuleVersion.status == "active"
            )
        ):
            old.status = "deprecated"
        rv.status = "active"
        rv.activated_at = datetime.now(UTC)
    db.add(rv)
    db.flush()
    write_audit(db, org_id=user.org_id, user_id=user.id, action="rule_version_created",
                resource_type="risk_rule_version", resource_id=rv.id,
                detail={"version_no": rv.version_no, "status": rv.status})
    return RuleVersionOut.model_validate(rv, from_attributes=True)


@router.post("/admin/rule-versions/{rv_id}/activate", response_model=RuleVersionOut)
def activate_rule_version(
    user: AdminOnlyUser,
    rv_id: str,
    db: Session = Depends(get_db),
):
    rv = db.get(RiskRuleVersion, rv_id)
    if rv is None or rv.org_id != user.org_id:
        raise NotFound("规则版本不存在")
    for old in db.scalars(
        select(RiskRuleVersion).where(
            RiskRuleVersion.org_id == user.org_id, RiskRuleVersion.status == "active"
        )
    ):
        old.status = "deprecated"
    rv.status = "active"
    rv.activated_at = datetime.now(UTC)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="rule_version_activated",
                resource_type="risk_rule_version", resource_id=rv.id,
                detail={"version_no": rv.version_no})
    db.flush()
    return RuleVersionOut.model_validate(rv, from_attributes=True)


# ---------- Admin: 审计日志 ----------
@router.get("/admin/audit-logs")
def list_audit_logs(
    user: AuditReaderUser,
    db: Session = Depends(get_db),
    action: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    stmt = select(AuditLog)
    if user.role != "PLATFORM_ADMIN":
        stmt = stmt.where(AuditLog.org_id == user.org_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=[
            {
                "id": r.id,
                "org_id": r.org_id,
                "user_id": r.user_id,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "detail": r.detail,
                "ip": r.ip,
                "request_id": r.request_id,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


# ---------- Ops ----------
@router.get("/health/live")
def health_live():
    """liveness 不依赖外部 LLM/DB。"""
    return {"status": "alive", "time": datetime.now(UTC).isoformat()}


@router.get("/health/ready")
def health_ready(db: Session = Depends(get_db)):
    """readiness 检查数据库与关键配置。"""
    settings = get_settings()
    checks: dict = {}
    try:
        db.execute(select(1))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {type(exc).__name__}"
    checks["llm"] = "configured" if settings.llm_configured else "not_configured"
    checks["embedding"] = "configured" if settings.embedding_configured else "not_configured"
    checks["smtp"] = "configured" if settings.smtp_configured else "not_configured"
    checks["task_broker"] = settings.task_broker
    ready = checks.get("database") == "ok"
    return {"status": "ready" if ready else "degraded", "checks": checks}


@router.get("/metrics")
def metrics(request: Request, user: AdminOnlyUser):
    """受保护的 Prometheus 指标端点。"""
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/constants")
def constants():
    """前端下拉常量。"""
    return {
        "code": "OK",
        "data": {
            "roles": list(ROLES),
            "alert_statuses": list(ALERT_STATUS),
        },
    }
