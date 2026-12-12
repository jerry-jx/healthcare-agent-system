"""业务 API：老人档案、体征、评估、膳食、高风险事件、通知。"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.deps import (
    CurrentUser,
    get_db,
    require_admin,
    require_roles,
    require_staff,
)
from app.core.errors import ConflictError, NotFound, PermissionDenied, ValidationError
from app.models import (
    AlertEvent,
    DietPlan,
    Elder,
    ElderFamilyBinding,
    HealthAssessment,
    NotificationTask,
    OutboxJob,
    User,
    VitalSign,
)
from app.schemas.business import (
    AlertOut,
    AlertReviewIn,
    AssessmentCreate,
    AssessmentOut,
    DietPlanCreate,
    DietPlanOut,
    NotificationOut,
    VitalBatchIn,
    VitalOut,
    VitalSignIn,
)
from app.schemas.common import PageData, PageMeta
from app.schemas.elder import BindingIn, ElderCreate, ElderOut, ElderUpdate, FamilyContactIn
from app.services import elder_service, vital_service
from app.services.audit_service import write_audit

# 类型别名（兼容 from __future__ import annotations 的字符串注解解析）
ElderManagerUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "CAREGIVER", "PLATFORM_ADMIN"))]
ReviewerUser = Annotated[User, Depends(require_roles("CAREGIVER", "ORG_ADMIN", "PLATFORM_ADMIN"))]
OrgAdminUser = Annotated[User, Depends(require_roles("ORG_ADMIN", "PLATFORM_ADMIN"))]
StaffUser = Annotated[User, Depends(require_staff)]

router = APIRouter(tags=["business"])


def _paged_count(session: Session, stmt) -> int:
    return session.scalar(select(func.count()).select_from(stmt.subquery())) or 0


def _elder_name_map(db: Session, elder_ids: set[str]) -> dict[str, str]:
    """批量查询老人姓名，避免列表接口 N+1 查询。"""
    if not elder_ids:
        return {}
    rows = db.execute(select(Elder.id, Elder.name).where(Elder.id.in_(elder_ids))).all()
    return {elder_id: name for elder_id, name in rows}


def _with_elder_names(db: Session, rows, schema):
    names = _elder_name_map(db, {row.elder_id for row in rows})
    result = []
    for row in rows:
        out = schema.model_validate(row, from_attributes=True)
        out.elder_name = names.get(row.elder_id)
        result.append(out)
    return result


def _with_elder_name(db: Session, obj, schema):
    out = schema.model_validate(obj, from_attributes=True)
    out.elder_name = _elder_name_map(db, {obj.elder_id}).get(obj.elder_id)
    return out


def _alert_checked(db: Session, user, alert_id: str) -> AlertEvent:
    event = db.get(AlertEvent, alert_id)
    if event is None or event.org_id != user.org_id:
        raise NotFound("高风险事件不存在")
    if user.role == "FAMILY":
        bound = db.scalar(
            select(ElderFamilyBinding.id).where(
                ElderFamilyBinding.elder_id == event.elder_id,
                ElderFamilyBinding.user_id == user.id,
            )
        )
        if bound is None:
            raise NotFound("高风险事件不存在")
    return event


# ---------- 老人档案 ----------
@router.get("/elders", response_model=PageData[ElderOut])
def list_elders(
    user: CurrentUser,
    db: Session = Depends(get_db),
    keyword: str | None = None,
    risk_level: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    items, total = elder_service.list_elders(
        db, user, keyword=keyword, risk_level=risk_level, status=status,
        page=page, page_size=page_size,
    )
    return PageData(
        items=[ElderOut.model_validate(e, from_attributes=True) for e in items],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/elders/family/summary")
def family_summaries(user: CurrentUser, db: Session = Depends(get_db)):
    if user.role != "FAMILY":
        raise PermissionDenied("仅家属角色可访问授权摘要")
    return {"code": "OK", "data": elder_service.family_summaries(db, user)}


@router.post("/elders", response_model=ElderOut)
def create_elder(
    user: ElderManagerUser,
    body: ElderCreate,
    db: Session = Depends(get_db),
):
    elder = elder_service.create_elder(db, user, body)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="elder_created",
                resource_type="elder", resource_id=elder.id, detail={"elder_no": elder.elder_no})
    return ElderOut.model_validate(elder, from_attributes=True)


@router.get("/elders/{elder_id}", response_model=ElderOut)
def get_elder(elder_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    elder = elder_service.get_elder_checked(db, user, elder_id)
    return ElderOut.model_validate(elder, from_attributes=True)


@router.put("/elders/{elder_id}", response_model=ElderOut)
def update_elder(
    elder_id: str,
    body: ElderUpdate,
    user: ElderManagerUser,
    db: Session = Depends(get_db),
):
    elder = elder_service.update_elder(db, user, elder_id, body)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="elder_updated",
                resource_type="elder", resource_id=elder.id, detail={"version": elder.version})
    return ElderOut.model_validate(elder, from_attributes=True)


@router.delete("/elders/{elder_id}")
def delete_elder(
    elder_id: str,
    user: OrgAdminUser,
    db: Session = Depends(get_db),
):
    elder = elder_service.soft_delete_elder(db, user, elder_id)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="elder_deleted",
                resource_type="elder", resource_id=elder.id)
    return {"code": "OK", "message": "已软删除"}


@router.post("/elders/{elder_id}/contacts")
def add_contact(
    elder_id: str,
    body: FamilyContactIn,
    user: ElderManagerUser,
    db: Session = Depends(get_db),
):
    contact = elder_service.add_contact(db, user, elder_id, body)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="contact_added",
                resource_type="family_contact", resource_id=contact.id,
                detail={"channels": contact.channels})
    return {"code": "OK", "data": {"id": contact.id}}


@router.post("/elders/bind-family")
def bind_family(
    body: BindingIn,
    user: OrgAdminUser,
    db: Session = Depends(get_db),
):
    elder = elder_service.get_elder_checked(db, user, body.elder_id)
    target = db.get(User, body.user_id)
    if target is None or target.org_id != user.org_id or target.role != "FAMILY":
        raise NotFound("家属用户不存在或角色不符")
    dup = db.scalar(
        select(ElderFamilyBinding).where(
            ElderFamilyBinding.elder_id == elder.id,
            ElderFamilyBinding.user_id == target.id,
        )
    )
    if dup is None:
        db.add(ElderFamilyBinding(
            org_id=user.org_id, elder_id=elder.id, user_id=target.id,
            scope=body.scope, created_by=user.id,
        ))
        db.flush()
    write_audit(db, org_id=user.org_id, user_id=user.id, action="family_bound",
                resource_type="elder", resource_id=elder.id,
                detail={"family_user": target.username, "scope": body.scope})
    return {"code": "OK", "message": "绑定成功"}


# ---------- 体征 ----------
@router.post("/elders/{elder_id}/vitals", response_model=VitalOut)
def create_vital(
    elder_id: str,
    body: VitalSignIn,
    user: StaffUser,
    trigger_assessment: bool = False,
    db: Session = Depends(get_db),
):
    vital, was_dup = vital_service.create_vital(db, user, elder_id, body)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="vital_created",
                resource_type="vital_sign", resource_id=vital.id,
                detail={"idempotent": was_dup, "elder": elder_id})
    return VitalOut.model_validate(vital, from_attributes=True)


@router.post("/elders/{elder_id}/vitals/batch")
def batch_vitals(
    elder_id: str,
    body: VitalBatchIn,
    user: StaffUser,
    db: Session = Depends(get_db),
):
    result = vital_service.batch_import(db, user, elder_id, body.items, source="api")
    write_audit(db, org_id=user.org_id, user_id=user.id, action="vital_batch_imported",
                resource_type="vital_sign",
                detail={"created": result["created"], "skipped": result["skipped"]})
    return {"code": "OK", "data": result}


@router.get("/elders/{elder_id}/vitals", response_model=list[VitalOut])
def list_vitals(
    elder_id: str,
    user: CurrentUser,
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
):
    vital_service.elder_exists(db, user.org_id, elder_id)
    if user.role == "FAMILY":
        raise PermissionDenied("家属无权查看完整体征数据")
    vitals = vital_service.latest_vitals(db, user.org_id, elder_id, limit)
    return [VitalOut.model_validate(v, from_attributes=True) for v in vitals]


# ---------- 健康评估 ----------
@router.post("/assessments", response_model=AssessmentOut)
async def create_assessment(
    body: AssessmentCreate,
    user: StaffUser,
):
    """创建评估（走 LangGraph health_assessment 分支，含幂等）。"""
    from app.agents.graph import graph_runtime
    from app.services.idempotency import reserve_request_id

    request_id = reserve_request_id(
        user.org_id, "assessment", f"elder:{body.elder_id}:vital:{body.vital_sign_id}"
    )
    state = {
        "request_id": request_id,
        "org_id": user.org_id,
        "user_id": user.id,
        "session_id": request_id,
        "message": body.symptoms or "",
        "elder_id": body.elder_id,
        "vital_sign_ids": [body.vital_sign_id] if body.vital_sign_id else [],
        "intent": "health_assessment",
    }
    result = await graph_runtime().run(state, thread_id=request_id)
    assessment = result.get("risk_assessment") or {}
    if not assessment.get("id"):
        raise ValidationError(result.get("answer") or "评估失败")
    from app.db.session import get_session_factory

    with get_session_factory()() as session:
        obj = session.get(HealthAssessment, assessment["id"])
        return _with_elder_name(session, obj, AssessmentOut)


@router.get("/assessments", response_model=PageData[AssessmentOut])
def list_assessments(
    user: CurrentUser,
    db: Session = Depends(get_db),
    elder_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(HealthAssessment).where(HealthAssessment.org_id == user.org_id)
    if elder_id:
        stmt = stmt.where(HealthAssessment.elder_id == elder_id)
    total = _paged_count(db, stmt)
    rows = db.scalars(
        stmt.order_by(HealthAssessment.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=_with_elder_names(db, rows, AssessmentOut),
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/assessments/{assessment_id}", response_model=AssessmentOut)
def get_assessment(assessment_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    obj = db.get(HealthAssessment, assessment_id)
    if obj is None or obj.org_id != user.org_id:
        raise NotFound("评估记录不存在")
    if user.role == "FAMILY":
        raise PermissionDenied("家属无权查看完整评估")
    return _with_elder_name(db, obj, AssessmentOut)


# ---------- 膳食 ----------
@router.post("/diet-plans", response_model=DietPlanOut)
async def create_diet_plan(
    body: DietPlanCreate,
    user: StaffUser,
):
    from app.agents.graph import graph_runtime
    from app.services.idempotency import reserve_request_id

    request_id = reserve_request_id(user.org_id, "diet", f"elder:{body.elder_id}")
    state = {
        "request_id": request_id,
        "org_id": user.org_id,
        "user_id": user.id,
        "session_id": request_id,
        "message": body.meal_requirements or "",
        "elder_id": body.elder_id,
        "diet_days": body.days,
        "intent": "diet_recommendation",
    }
    if body.assessment_id:
        state["risk_assessment"] = {"id": body.assessment_id}
    result = await graph_runtime().run(state, thread_id=request_id)
    plan = result.get("diet_plan") or {}
    if not plan.get("id"):
        raise ValidationError(result.get("answer") or "膳食生成失败")
    from app.db.session import get_session_factory

    with get_session_factory()() as session:
        obj = session.get(DietPlan, plan["id"])
        return _with_elder_name(session, obj, DietPlanOut)


@router.get("/diet-plans", response_model=PageData[DietPlanOut])
def list_diet_plans(
    user: CurrentUser,
    db: Session = Depends(get_db),
    elder_id: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(DietPlan).where(DietPlan.org_id == user.org_id)
    if elder_id:
        stmt = stmt.where(DietPlan.elder_id == elder_id)
    total = _paged_count(db, stmt)
    rows = db.scalars(
        stmt.order_by(DietPlan.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=_with_elder_names(db, rows, DietPlanOut),
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/diet-plans/{plan_id}", response_model=DietPlanOut)
def get_diet_plan(plan_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    obj = db.get(DietPlan, plan_id)
    if obj is None or obj.org_id != user.org_id:
        raise NotFound("膳食计划不存在")
    if user.role == "FAMILY":
        raise PermissionDenied("家属无权查看膳食计划")
    return _with_elder_name(db, obj, DietPlanOut)


@router.post("/diet-plans/{plan_id}/review")
def review_diet_plan(
    plan_id: str,
    action: str,
    comment: str | None = None,
    user: StaffUser = None,
    db: Session = Depends(get_db),
):
    if action not in ("approve", "reject"):
        raise ValidationError("action 取值非法")
    obj = db.get(DietPlan, plan_id)
    if obj is None or obj.org_id != user.org_id:
        raise NotFound("膳食计划不存在")
    obj.review_status = "approved" if action == "approve" else "rejected"
    write_audit(db, org_id=user.org_id, user_id=user.id, action=f"diet_{action}",
                resource_type="diet_plan", resource_id=plan_id, detail={"comment": comment})
    return {"code": "OK", "data": {"review_status": obj.review_status}}


# ---------- 高风险事件 ----------
@router.get("/alerts", response_model=PageData[AlertOut])
def list_alerts(
    user: CurrentUser,
    db: Session = Depends(get_db),
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(AlertEvent).where(AlertEvent.org_id == user.org_id)
    if user.role == "FAMILY":
        stmt = stmt.where(
            AlertEvent.elder_id.in_(
                select(ElderFamilyBinding.elder_id).where(
                    ElderFamilyBinding.user_id == user.id
                )
            )
        )
    if status:
        stmt = stmt.where(AlertEvent.status == status)
    total = _paged_count(db, stmt)
    rows = db.scalars(
        stmt.order_by(AlertEvent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=_with_elder_names(db, rows, AlertOut),
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/alerts/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    event = _alert_checked(db, user, alert_id)
    return _with_elder_name(db, event, AlertOut)


@router.post("/alerts/{alert_id}/review", response_model=AlertOut)
def review_alert_endpoint(
    alert_id: str,
    body: AlertReviewIn,
    user: ReviewerUser,
    db: Session = Depends(get_db),
):
    """独立审批入口（不经 LangGraph 恢复，直接走状态机）。"""
    from app.notifications.dispatch import review_alert

    event = review_alert(db, user, alert_id, body.action, body.comment)
    write_audit(db, org_id=user.org_id, user_id=user.id, action=f"alert_{body.action}",
                resource_type="alert_event", resource_id=alert_id,
                detail={"comment": body.comment})
    return _with_elder_name(db, event, AlertOut)


@router.post("/alerts/{alert_id}/resume-run", response_model=AlertOut)
async def resume_alert_run(
    alert_id: str,
    body: AlertReviewIn,
    user: ReviewerUser,
    db: Session = Depends(get_db),
):
    """从 LangGraph interrupt 检查点恢复执行（审批 → 恢复图 → 通知任务）。"""
    from app.agents.graph import graph_runtime
    from app.notifications.dispatch import review_alert

    event = _alert_checked(db, user, alert_id)
    event = review_alert(db, user, alert_id, body.action, body.comment)
    write_audit(db, org_id=user.org_id, user_id=user.id, action=f"alert_{body.action}_resume",
                resource_type="alert_event", resource_id=alert_id,
                detail={"comment": body.comment})

    thread_id = event.thread_id or event.id
    decision = {
        "action": body.action,
        "comment": body.comment or "",
        "reviewer_id": user.id,
    }
    try:
        await graph_runtime().resume(thread_id, decision)
    except Exception as exc:  # noqa: BLE001
        # 图恢复失败（如检查点缺失）不影响已完成的审批状态
        write_audit(db, org_id=user.org_id, user_id=user.id, action="alert_resume_graph_error",
                    resource_type="alert_event", resource_id=alert_id,
                    detail={"error": str(exc)[:200]})
    db.expire_all()
    event = db.get(AlertEvent, alert_id)
    return _with_elder_name(db, event, AlertOut)


@router.post("/alerts/{alert_id}/close", response_model=AlertOut)
def close_alert(
    alert_id: str,
    user: ReviewerUser,
    db: Session = Depends(get_db),
):
    from app.notifications.dispatch import close_alert

    event = close_alert(db, user, alert_id)
    write_audit(db, org_id=user.org_id, user_id=user.id, action="alert_closed",
                resource_type="alert_event", resource_id=alert_id)
    return _with_elder_name(db, event, AlertOut)


# ---------- 通知 ----------
@router.get("/notifications", response_model=PageData[NotificationOut])
def list_notifications(
    user: CurrentUser,
    db: Session = Depends(get_db),
    alert_id: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(NotificationTask).where(NotificationTask.org_id == user.org_id)
    if alert_id:
        stmt = stmt.where(NotificationTask.alert_event_id == alert_id)
    if status:
        stmt = stmt.where(NotificationTask.status == status)
    total = _paged_count(db, stmt)
    rows = db.scalars(
        stmt.order_by(NotificationTask.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PageData(
        items=[NotificationOut.model_validate(r, from_attributes=True) for r in rows],
        meta=PageMeta(page=page, page_size=page_size, total=total),
    )


@router.get("/notifications/{task_id}", response_model=NotificationOut)
def get_notification(task_id: str, user: CurrentUser, db: Session = Depends(get_db)):
    task = db.get(NotificationTask, task_id)
    if task is None or task.org_id != user.org_id:
        raise NotFound("通知任务不存在")
    return NotificationOut.model_validate(task, from_attributes=True)


@router.post("/notifications/{task_id}/retry", response_model=NotificationOut)
def retry_notification(
    task_id: str,
    user: ReviewerUser,
    db: Session = Depends(get_db),
):
    """人工重试失败/未配置的通知任务。"""
    task = db.get(NotificationTask, task_id)
    if task is None or task.org_id != user.org_id:
        raise NotFound("通知任务不存在")
    if task.status in ("pending", "sending"):
        raise ConflictError("任务正在处理中")
    if task.status == "sent":
        raise ConflictError("任务已发送成功，无需重试")
    task.status = "pending"
    task.next_retry_at = datetime.now(UTC)
    key = f"send_notify:{task.id}"
    dup = db.scalar(select(OutboxJob).where(OutboxJob.unique_key == key))
    if dup is not None and dup.status in ("failed", "done"):
        dup.status = "pending"
        dup.run_at = datetime.now(UTC)
        dup.last_error = None
    elif dup is None:
        db.add(OutboxJob(
            task_type="send_notification",
            payload={"notification_task_id": task.id, "org_id": task.org_id},
            unique_key=key,
        ))
    write_audit(db, org_id=user.org_id, user_id=user.id, action="notification_manual_retry",
                resource_type="notification_task", resource_id=task_id)
    db.flush()
    return NotificationOut.model_validate(task, from_attributes=True)
