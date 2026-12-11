"""高风险分支节点：create_alert → human_review_interrupt → 路由 → 通知/关闭。

- 一个评估只创建一个幂等事件（assessment_id 唯一约束）。
- interrupt() 暂停等待人工审批；恢复由 Command(resume) 继续。
- 审批前绝不创建/发送任何通知任务。
"""
from __future__ import annotations

from datetime import UTC, datetime

from langgraph.types import interrupt
from sqlalchemy import select

from app.agents.state import AgentState
from app.core.logging import get_logger
from app.core.metrics import ALERT_EVENTS, GRAPH_NODE_LATENCY
from app.db.session import async_db_session
from app.models import AlertEvent, OutboxJob
from app.services.audit_service import write_audit

log = get_logger("graph.alert")


def _next_alert_no(session, org_id: str) -> str:
    count = len(session.scalars(
        select(AlertEvent.id).where(AlertEvent.org_id == org_id)
    ).all())
    return f"ALERT-{datetime.now(UTC).strftime('%Y%m%d')}-{count + 1:04d}"


async def create_alert(state: AgentState) -> dict:
    """评估为 HIGH 时创建高风险事件（幂等）。"""
    assessment = state.get("risk_assessment") or {}
    assessment_id = assessment.get("id")
    org_id = state["org_id"]
    elder_profile = state.get("elder_profile") or {}
    elder_id = elder_profile.get("id") or state.get("elder_id")

    if not assessment_id or not elder_id:
        return {"errors": ["创建高风险事件缺少评估或老人信息"], "finished": True}

    async with async_db_session() as session:
        existing = session.scalar(
            select(AlertEvent).where(AlertEvent.assessment_id == assessment_id)
        )
        if existing is not None:
            ALERT_EVENTS.labels(org=org_id, status=existing.status).inc()
            return {
                "current_node": "create_alert",
                "alert_event": {
                    "id": existing.id,
                    "alert_no": existing.alert_no,
                    "status": existing.status,
                    "idempotent": True,
                },
                "requires_human": existing.status == "PENDING_REVIEW",
                "approval_status": existing.status,
            }

        event = AlertEvent(
            org_id=org_id,
            alert_no=_next_alert_no(session, org_id),
            elder_id=elder_id,
            assessment_id=assessment_id,
            risk_summary=assessment.get("risk_summary", ""),
            status="PENDING_REVIEW",
            thread_id=state.get("session_id"),
            created_by=state.get("user_id"),
        )
        session.add(event)
        session.flush()
        ALERT_EVENTS.labels(org=org_id, status="PENDING_REVIEW").inc()
        write_audit(
            session, org_id=org_id, user_id=state.get("user_id"),
            action="alert_created", resource_type="alert_event", resource_id=event.id,
            detail={"alert_no": event.alert_no, "risk": "HIGH"},
            request_id=state.get("request_id"),
        )

        return {
            "current_node": "create_alert",
            "alert_event": {
                "id": event.id,
                "alert_no": event.alert_no,
                "status": event.status,
            },
            "requires_human": True,
        }


async def human_review_interrupt(state: AgentState) -> dict:
    """LangGraph 人工审批节点：持久化暂停，等待 Command(resume)。"""
    event_info = state.get("alert_event") or {}
    payload = {
        "type": "alert_review",
        "alert_event_id": event_info.get("id"),
        "alert_no": event_info.get("alert_no"),
        "risk_summary": state.get("risk_assessment", {}).get("risk_summary"),
        "matched_rules": state.get("risk_assessment", {}).get("matched_rules"),
        "vitals_snapshot": state.get("risk_assessment", {}),
        "message": "高风险事件等待护理人员或机构管理员复核。批准后将创建家属通知任务。",
    }
    # interrupt() 挂起图执行并持久化检查点；恢复时返回审批结果
    decision = interrupt(payload)
    action = (decision or {}).get("action")
    comment = (decision or {}).get("comment", "")
    reviewer_id = (decision or {}).get("reviewer_id")

    if action not in ("approve", "reject"):
        return {
            "approval_status": "pending",
            "errors": [f"非法审批动作: {action}"],
            "requires_human": True,
        }

    async with async_db_session() as session:
        from app.notifications.dispatch import review_alert

        event = session.get(AlertEvent, event_info.get("id"))
        if event is None:
            return {"errors": ["高风险事件不存在"], "finished": True}
        # 状态机校验在 review_alert 内完成（幂等重放安全：已审批直接跳过）
        if event.status == "PENDING_REVIEW":
            event = review_alert(session, _Reviewer(reviewer_id, event.org_id), event.id, action, comment)
            write_audit(
                session, org_id=event.org_id, user_id=reviewer_id,
                action=f"alert_{action}", resource_type="alert_event", resource_id=event.id,
                detail={"comment": comment}, request_id=state.get("request_id"),
            )

    return {
        "current_node": "human_review",
        "approval_status": "approved" if action == "approve" else "rejected",
        "requires_human": False,
        "updated_at": datetime.now(UTC).isoformat(),
    }


class _Reviewer:
    """审批恢复场景下的轻量用户上下文（org 校验用）。"""

    def __init__(self, user_id: str | None, org_id: str) -> None:
        self.id = user_id or "system"
        self.org_id = org_id
        self.role = "ORG_ADMIN"


async def notification_or_close(state: AgentState) -> dict:
    """审批后路由：approved 创建通知任务（异步 outbox 发送）；rejected 直接可关闭。"""
    approval = state.get("approval_status")
    event_info = state.get("alert_event") or {}
    event_id = event_info.get("id")

    async with async_db_session() as session:
        event = session.get(AlertEvent, event_id)
        if event is None:
            return {"errors": ["高风险事件不存在"], "finished": True}

        if approval == "rejected":
            return {
                "current_node": "notification_or_close",
                "answer": f"高风险事件 {event.alert_no} 已驳回，未向家属发送任何通知。",
                "finished": True,
            }

        if approval != "approved":
            return {"errors": ["未批准的事件不创建通知"], "finished": True}

        from app.notifications.dispatch import create_notification_tasks

        tasks = create_notification_tasks(session, _Reviewer(state.get("user_id"), state["org_id"]), event.id)
        # 提交异步发送任务到 outbox（不在图内阻塞发送）
        submitted = 0
        for task in tasks:
            key = f"send_notify:{task.id}"
            dup = session.scalar(select(OutboxJob).where(OutboxJob.unique_key == key))
            if dup is None:
                session.add(OutboxJob(
                    task_type="send_notification",
                    payload={"notification_task_id": task.id, "org_id": task.org_id},
                    unique_key=key,
                ))
                submitted += 1
        session.flush()
        GRAPH_NODE_LATENCY.labels(node="notification_or_close").observe(0.01)

        unconfigured_channels = [t.channel for t in tasks if t.channel == "sms"]
        answer = (
            f"高风险事件 {event.alert_no} 已批准，创建 {len(tasks)} 个通知任务"
            f"（异步发送 {submitted} 个）。"
        )
        if unconfigured_channels:
            answer += "短信通道未配置供应商，对应任务将标记为不可用。"
        return {
            "current_node": "notification_or_close",
            "notification_tasks": [
                {"id": t.id, "channel": t.channel, "contact_name": t.contact_name, "status": t.status}
                for t in tasks
            ],
            "answer": answer,
            "finished": True,
        }
