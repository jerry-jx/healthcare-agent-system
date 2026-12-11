"""高风险事件全流程端到端：interrupt 审批 → 恢复 → 幂等 → 通知门禁。"""
from __future__ import annotations

import uuid

import pytest


async def _login(client, username, password):
    resp = await client.post("/api/v1/auth/login", json={
        "username": username, "password": password,
    })
    return resp.json()["access_token"]


async def _create_high_assessment(client, seed_data, headers):
    resp = await client.post(
        f"/api/v1/elders/{seed_data['elder_high']}/vitals",
        headers=headers, json={"spo2": 88, "heart_rate": 130},
    )
    assert resp.status_code == 200
    resp = await client.post(
        "/api/v1/assessments", headers=headers,
        json={"elder_id": seed_data["elder_high"]},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_high_flow_interrupt_and_resume(client, seed_data, fake_llm, graph_runtime_started):
    """验收场景 2+8：高风险创建唯一事件 → interrupt → 审批恢复 → 服务重启后仍可恢复。"""
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    assessment = await _create_high_assessment(client, seed_data, headers)
    assert assessment["risk_level"] == "HIGH"

    # 评估 API 走的是独立运行（无 chat session），事件由 resume-run/独立审批路径处理
    from app.db.session import db_session
    from app.models import AlertEvent

    with db_session() as session:
        event = None
        for _ in range(5):
            event = session.query(AlertEvent).filter(
                AlertEvent.assessment_id == assessment["id"]
            ).first()
            if event is not None:
                break
            import asyncio
            await asyncio.sleep(0.2)

    # 评估 API 的图会同步创建事件（health_assessment → risk_router → create_alert）
    assert event is not None, "HIGH 评估应创建高风险事件"
    assert event.status == "PENDING_REVIEW"

    # 审批前通知任务数必须为 0（验收场景 2）
    from app.models import NotificationTask

    with db_session() as session:
        tasks = session.query(NotificationTask).filter(
            NotificationTask.alert_event_id == event.id
        ).all()
    assert len(tasks) == 0

    # LangGraph interrupt 恢复路径（用独立 thread_id 模拟 chat 启动的高风险流）
    thread_id = uuid.uuid4().hex
    state = {
        "request_id": uuid.uuid4().hex,
        "org_id": seed_data["org_id"],
        "user_id": seed_data["users"]["care_a"],
        "session_id": thread_id,
        "message": "老人血氧偏低需要评估",
        "elder_id": seed_data["elder_high"],
        "intent": "health_assessment",
    }
    result = await graph_runtime_started.run(state, thread_id=thread_id)
    assert result.get("requires_human") is True
    assert (result.get("alert_event") or {}).get("status") == "PENDING_REVIEW"

    # 重启模拟：停再启（checkpointer 持久化在 SQLite 文件）
    await graph_runtime_started.stop()
    await graph_runtime_started.start()

    # 审批恢复（Command(resume)）
    resume_result = await graph_runtime_started.resume(thread_id, {
        "action": "approve", "comment": "确认高风险，批准通知", "reviewer_id": seed_data["users"]["care_a"],
    })
    assert resume_result.get("approval_status") == "approved"
    tasks = resume_result.get("notification_tasks") or []
    assert len(tasks) >= 1  # 两个启用的家属联系人 × email 渠道

    # 通知任务落库且状态为 pending（未配置 SMTP 时由 outbox 处理为 unconfigured/failed）
    from app.models import NotificationTask

    with db_session() as session:
        task_ids = [t["id"] for t in tasks]
        rows = [session.get(NotificationTask, tid) for tid in task_ids]
        assert all(r is not None for r in rows)
        # 不存在 sent 状态：SMTP 未配置绝不能伪装成功
        assert all(r.status != "sent" for r in rows)


async def test_alert_idempotent_per_assessment(client, seed_data, fake_llm, graph_runtime_started):
    """同一评估重复执行图不重复建单（验收场景 4）。"""
    from app.db.session import db_session
    from app.models import AlertEvent

    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    assessment = await _create_high_assessment(client, seed_data, headers)

    with db_session() as session:
        count1 = session.query(AlertEvent).filter(
            AlertEvent.assessment_id == assessment["id"]
        ).count()
    assert count1 == 1

    # 重复提交相同 request_id 的评估
    resp = await client.post(
        "/api/v1/assessments", headers=headers,
        json={"elder_id": seed_data["elder_high"]},
    )
    assert resp.json()["id"] == assessment["id"]
    with db_session() as session:
        count2 = session.query(AlertEvent).filter(
            AlertEvent.assessment_id == assessment["id"]
        ).count()
    assert count2 == 1


async def test_reject_requires_comment(client, seed_data):
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post(
        "/api/v1/alerts/none/review", headers=headers,
        json={"action": "reject", "comment": ""},
    )
    assert resp.status_code == 422  # 驳回必须填写原因


async def test_illegal_state_transition(client, seed_data):
    """非法状态迁移被拒绝。"""
    from app.db.session import db_session
    from app.models import AlertEvent, OutboxJob

    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}

    # 直接构造一个 APPROVED 事件再审批 -> 冲突
    from datetime import UTC, datetime

    from app.models import HealthAssessment

    with db_session() as session:
        assessment = HealthAssessment(
            org_id=seed_data["org_id"], elder_id=seed_data["elder_high"],
            risk_level="HIGH", risk_summary="非法迁移测试",
            abnormal_metrics=[], matched_rules=[], data_missing=[],
            suggested_actions=[], recommend_diet=False, create_alert=True,
            need_review=True, confidence=0.8, input_snapshot={},
            model_info={}, request_id=f"illegal-{uuid.uuid4().hex[:8]}",
            created_by=seed_data["users"]["care_a"],
        )
        session.add(assessment)
        session.flush()
        event = AlertEvent(
            org_id=seed_data["org_id"], alert_no=f"ALERT-T-{uuid.uuid4().hex[:8]}",
            elder_id=seed_data["elder_high"],
            assessment_id=assessment.id,
            risk_summary="测试", status="APPROVED",
        )
        session.add(event)
        session.flush()
        event_id = event.id

    resp = await client.post(
        f"/api/v1/alerts/{event_id}/review", headers=headers,
        json={"action": "approve", "comment": "重复审批"},
    )
    assert resp.status_code == 409


async def test_sms_unconfigured_explicit(client, seed_data, fake_llm, graph_runtime_started):
    """短信未配置时明确标记，不伪装成功（验收场景 3）。"""
    from app.db.session import db_session
    from app.models import FamilyContact

    with db_session() as session:
        contact = FamilyContact(
            org_id=seed_data["org_id"], elder_id=seed_data["elder_high"],
            name="家属戊", relation="daughter", phone="13800000001",
            priority=3, enabled=True, channels=["sms"],
        )
        session.add(contact)
        session.flush()
        contact_id = contact.id

    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}

    thread_id = uuid.uuid4().hex
    state = {
        "request_id": uuid.uuid4().hex,
        "org_id": seed_data["org_id"],
        "user_id": seed_data["users"]["care_a"],
        "session_id": thread_id,
        "message": "评估老人乙",
        "elder_id": seed_data["elder_high"],
        "intent": "health_assessment",
    }
    result = await graph_runtime_started.run(state, thread_id=thread_id)
    assert result.get("requires_human") is True

    resume_result = await graph_runtime_started.resume(thread_id, {
        "action": "approve", "comment": "批准", "reviewer_id": seed_data["users"]["care_a"],
    })
    tasks = resume_result.get("notification_tasks") or []
    sms_tasks = [t for t in tasks if t["channel"] == "sms"]
    assert len(sms_tasks) == 1

    # outbox worker 处理后 sms 任务状态为 unconfigured
    from app.workers.outbox import run_outbox_worker_once

    for _ in range(3):
        await run_outbox_worker_once()

    from app.models import NotificationTask

    with db_session() as session:
        row = session.get(NotificationTask, sms_tasks[0]["id"])
        assert row.status == "unconfigured"
        assert "未配置" in (row.last_error or "")


async def test_duplicate_notification_tasks_deduped(client, seed_data):
    """重复提交审批/通知请求不产生重复任务（验收场景 4）。"""
    from app.notifications.dispatch import create_notification_tasks
    from app.db.session import db_session
    from app.models import AlertEvent, NotificationTask, User

    with db_session() as session:
        from app.models import HealthAssessment

        assessment = HealthAssessment(
            org_id=seed_data["org_id"], elder_id=seed_data["elder_high"],
            risk_level="HIGH", risk_summary="去重测试",
            abnormal_metrics=[], matched_rules=[], data_missing=[],
            suggested_actions=[], recommend_diet=False, create_alert=True,
            need_review=True, confidence=0.8, input_snapshot={},
            model_info={}, request_id=f"dedup-{uuid.uuid4().hex[:8]}",
            created_by=seed_data["users"]["care_a"],
        )
        session.add(assessment)
        session.flush()
        event = AlertEvent(
            org_id=seed_data["org_id"], alert_no=f"ALERT-D-{uuid.uuid4().hex[:8]}",
            elder_id=seed_data["elder_high"],
            assessment_id=assessment.id,
            risk_summary="测试", status="APPROVED",
        )
        session.add(event)
        session.flush()
        event_id = event.id
        user = session.get(User, seed_data["users"]["care_a"])

    with db_session() as session:
        tasks1 = create_notification_tasks(session, user, event_id)
    with db_session() as session:
        tasks2 = create_notification_tasks(session, user, event_id)

    assert len(tasks1) == len(tasks2)  # 幂等键去重后数量一致
    with db_session() as session:
        total = session.query(NotificationTask).filter(
            NotificationTask.alert_event_id == event_id
        ).count()
        assert total == len(tasks1)


async def test_family_cannot_review(client, seed_data):
    token = await _login(client, "fam_a", "Family@123456")
    resp = await client.post(
        "/api/v1/alerts/none/review",
        headers={"Authorization": f"Bearer {token}"},
        json={"action": "approve", "comment": "家属不能审批"},
    )
    assert resp.status_code == 403
