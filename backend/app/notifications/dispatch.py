"""通知分发：幂等任务创建、审批门禁、指数退避重试、部分成功聚合。"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, PermissionDenied, ValidationError
from app.core.logging import get_logger
from app.core.metrics import NOTIFICATIONS
from app.models import (
    AlertEvent,
    AlertReview,
    Elder,
    NotificationAttempt,
    NotificationTask,
    User,
)
from app.notifications.channels import get_channel

log = get_logger("notifications.dispatch")


def build_family_notification_content(
    elder: Elder, alert: AlertEvent, *, for_family: bool = True
) -> tuple[str, str]:
    """面向家属的通知内容：隐藏不必要的健康隐私，仅给安全提示。"""
    settings = get_settings()
    if for_family:
        subject = f"[{settings.app_name}] {elder.name} 健康状况关注提醒"
        body = (
            f"尊敬的家属：\n\n"
            f"您亲属 {elder.name} 的健康监测产生了需要关注的情况，"
            f"机构工作人员已介入处理，如有需要会与您进一步联系。\n"
            f"事件编号：{alert.alert_no}\n"
            f"如需了解详情请联系机构工作人员，紧急情况请拨打当地急救服务。\n\n"
            f"（本消息由系统自动生成，请勿直接回复）"
        )
        return subject, body
    subject = f"[{settings.app_name}] 高风险事件通知 {alert.alert_no}"
    body = f"高风险事件 {alert.alert_no}：{alert.risk_summary[:200]}"
    return subject, body


def create_notification_tasks(session: Session, user: User, alert_event_id: str) -> list[NotificationTask]:
    """审批通过后创建通知任务（幂等：事件+联系人+渠道唯一键）。"""
    event = session.get(AlertEvent, alert_event_id)
    if event is None or event.org_id != user.org_id:
        raise ValidationError("高风险事件不存在")
    if event.status == "NOTIFYING":
        # 幂等重入：已创建过任务，直接返回
        existing = list(session.scalars(
            select(NotificationTask).where(NotificationTask.alert_event_id == event.id)
        ))
        if existing:
            return existing
    if event.status not in ("APPROVED", "NOTIFYING"):
        raise ConflictError(f"事件状态 {event.status} 不允许创建通知任务（须先审批通过）")

    from sqlalchemy.orm import selectinload

    elder = session.scalar(
        select(Elder).where(Elder.id == event.elder_id).options(selectinload(Elder.family_contacts))
    )
    assert elder is not None
    contacts = list(elder.family_contacts)

    tasks: list[NotificationTask] = []
    max_retries = get_settings().notification_max_retries
    for contact in contacts:
        if not contact.enabled:
            continue
        for channel in contact.channels:
            if channel not in ("email", "webhook", "sms"):
                continue
            idem_key = f"alert:{event.id}:contact:{contact.id}:channel:{channel}"
            dup = session.scalar(
                select(NotificationTask).where(NotificationTask.idempotency_key == idem_key)
            )
            if dup is not None:
                tasks.append(dup)
                continue
            recipient = contact.email if channel == "email" else (
                contact.webhook_url if channel == "webhook" else contact.phone or ""
            )
            if not recipient:
                continue
            subject, body = build_family_notification_content(elder, event, for_family=(contact.relation != "机构内部"))
            tasks.append(NotificationTask(
                org_id=event.org_id,
                alert_event_id=event.id,
                contact_id=contact.id,
                contact_name=contact.name,
                channel=channel,
                recipient=recipient,
                idempotency_key=idem_key,
                status="pending",
                content_snapshot={"subject": subject, "body": body},
                max_retries=max_retries,
            ))
    session.add_all(tasks)
    event.status = "NOTIFYING"
    session.flush()
    return tasks


async def send_task(session: Session, task: NotificationTask) -> NotificationTask:
    """发送单个通知任务：记录尝试、指数退避、明确失败。调用方负责状态聚合。"""
    if task.status == "sent":
        return task  # 幂等：已发送不重复发送
    if task.status == "sending":
        return task  # 正在发送，避免并发重复
    task.status = "sending"
    session.add(task)
    session.flush()

    channel = get_channel(task.channel)
    attempt_no = task.retry_count + 1
    snapshot = task.content_snapshot
    outcome_obj = await channel.send(task.recipient, snapshot.get("subject", ""), snapshot.get("body", ""))

    session.add(NotificationAttempt(
        notification_task_id=task.id,
        attempt_no=attempt_no,
        outcome=outcome_obj.outcome,
        provider_response=outcome_obj.provider_response,
        error=outcome_obj.error,
    ))

    if outcome_obj.outcome == "sent":
        task.status = "sent"
        task.sent_at = datetime.now(UTC)
        task.last_error = None
        NOTIFICATIONS.labels(channel=task.channel, outcome="sent").inc()
    elif outcome_obj.outcome == "unconfigured":
        task.status = "unconfigured"
        task.last_error = outcome_obj.error
        NOTIFICATIONS.labels(channel=task.channel, outcome="unconfigured").inc()
        # 未配置不重试（重试也不会成功），等待人工处理配置后手动重试
    else:
        task.retry_count = attempt_no
        task.last_error = outcome_obj.error
        if attempt_no >= task.max_retries:
            task.status = "failed"
            task.next_retry_at = None
            NOTIFICATIONS.labels(channel=task.channel, outcome="failed").inc()
        else:
            task.status = "pending"
            backoff = get_settings().notification_backoff_base_seconds
            delay = min(backoff * (2 ** (attempt_no - 1)), 3600)
            task.next_retry_at = datetime.now(UTC) + timedelta(seconds=delay)
            NOTIFICATIONS.labels(channel=task.channel, outcome="retry").inc()
    session.flush()
    return task


def aggregate_event_status(session: Session, event: AlertEvent) -> str:
    """根据任务结果聚合事件通知状态：NOTIFIED / PARTIALLY_FAILED / FAILED。"""
    tasks = list(session.scalars(
        select(NotificationTask).where(NotificationTask.alert_event_id == event.id)
    ))
    if not tasks:
        event.status = "FAILED"
        event.closed_at = None
        session.flush()
        return event.status
    sent = sum(1 for t in tasks if t.status == "sent")
    unconfigured = sum(1 for t in tasks if t.status == "unconfigured")
    failed = sum(1 for t in tasks if t.status == "failed")
    pending = sum(1 for t in tasks if t.status in ("pending", "sending"))
    if pending:
        event.status = "NOTIFYING"
    elif sent == len(tasks):
        event.status = "NOTIFIED"
    elif failed == len(tasks) and sent == 0:
        event.status = "FAILED"
    else:
        event.status = "PARTIALLY_FAILED"
    session.flush()
    return event.status


def review_alert(
    session: Session, user: User, alert_event_id: str, action: str, comment: str | None
) -> AlertEvent:
    """审批状态机：PENDING_REVIEW -> APPROVED/REJECTED。非法迁移抛错。"""
    event = session.get(AlertEvent, alert_event_id)
    if event is None or event.org_id != user.org_id:
        raise ValidationError("高风险事件不存在")
    if user.role not in ("CAREGIVER", "ORG_ADMIN", "PLATFORM_ADMIN"):
        raise PermissionDenied("当前角色无审批权限")
    if action == "approve" and not (comment or "").strip():
        raise ValidationError("批准时建议填写复核意见")
    if event.status != "PENDING_REVIEW":
        raise ConflictError(f"非法状态迁移：当前状态 {event.status} 不允许 {action}")

    session.add(AlertReview(
        alert_event_id=event.id,
        reviewer_id=user.id,
        action=action,
        comment=comment,
    ))
    if action == "approve":
        event.status = "APPROVED"
    else:
        event.status = "REJECTED"
        comment and log.info("alert rejected", extra={"ctx": {"alert_no": event.alert_no}})
    event.reviewed_at = datetime.now(UTC)
    event.assignee_id = user.id
    session.flush()
    return event


def close_alert(session: Session, user: User, alert_event_id: str) -> AlertEvent:
    event = session.get(AlertEvent, alert_event_id)
    if event is None or event.org_id != user.org_id:
        raise ValidationError("高风险事件不存在")
    if event.status not in ("NOTIFIED", "PARTIALLY_FAILED", "FAILED", "REJECTED"):
        raise ConflictError(f"非法状态迁移：当前状态 {event.status} 不允许关闭")
    event.status = "CLOSED"
    event.closed_at = datetime.now(UTC)
    session.flush()
    return event
