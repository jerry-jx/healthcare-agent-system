"""通知通道测试：SMTP 本地可控服务器验证、Webhook SSRF 防护、幂等重试。"""
from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.notifications.channels import WebhookChannel, _assert_public_http_url
from app.models import OutboxJob


def _make_assessment(session, seed_data, request_tag: str):
    from datetime import UTC, datetime

    from app.models import HealthAssessment

    assessment = HealthAssessment(
        org_id=seed_data["org_id"], elder_id=seed_data["elder_high"],
        risk_level="HIGH", risk_summary=f"测试评估 {request_tag}",
        abnormal_metrics=[], matched_rules=[], data_missing=[],
        suggested_actions=[], recommend_diet=False, create_alert=True,
        need_review=True, confidence=0.8, input_snapshot={},
        model_info={}, request_id=f"test-{request_tag}",
        created_by=seed_data["users"]["care_a"],
    )
    session.add(assessment)
    session.flush()
    return assessment



def _test_settings():
    from app.core.config import Settings

    return Settings(
        database_url=os.environ["DATABASE_URL"],
        notification_backoff_base_seconds=0,
        notification_max_retries=5,
        webhook_timeout_seconds=2,
    )


async def test_smtp_local_delivery():
    """需求 12.2：邮件用本地可控测试服务器验证，不访问真实家属。

    aiosmtpd 绑定 127.0.0.1 随机端口，测试结束立即停止。
    """
    aiosmtpd = pytest.importorskip("aiosmtpd")
    aiosmtplib = pytest.importorskip("aiosmtplib")
    from aiosmtpd.controller import Controller

    received: list = []

    class Sink:
        async def handle_DATA(self, server, session, envelope):  # noqa: ANN001
            received.append(envelope)
            return "250 OK"

    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]
    controller = Controller(Sink(), hostname="127.0.0.1", port=free_port)
    controller.start()
    try:
        port = free_port
        from email.message import EmailMessage

        msg = EmailMessage()
        msg["From"] = "system@example.com"
        msg["To"] = "family@example.com"
        msg["Subject"] = "测试通知"
        msg.set_content("测试内容")
        await asyncio.wait_for(
            aiosmtplib.send(msg, hostname="127.0.0.1", port=port, use_tls=False, timeout=10),
            timeout=15,
        )
        await asyncio.sleep(0.3)
        assert len(received) == 1
        import email as email_lib

        parsed = email_lib.message_from_bytes(received[0].original_content or received[0].content)
        subject = str(email_lib.header.make_header(email_lib.header.decode_header(parsed["Subject"])))
        assert "测试通知" in subject
    finally:
        controller.stop()


def test_webhook_ssrf_blocked():
    """Webhook 防 SSRF：内网/回环/非法协议地址被拒绝。"""
    for url in [
        "http://127.0.0.1/hook",
        "http://localhost/hook",
        "http://10.0.0.5/hook",
        "http://192.168.1.1/hook",
        "file:///etc/passwd",
        "ftp://example.com/x",
    ]:
        with pytest.raises(ValueError):
            _assert_public_http_url(url)


def test_webhook_public_url_allowed():
    _assert_public_http_url("https://example.com/hook")


async def test_webhook_failure_outcome():
    channel = WebhookChannel()
    outcome = await channel.send("https://nonexistent.invalid.example/hook", "s", "b")
    assert outcome.outcome == "failed"


async def test_notification_retry_backoff_and_max(
    seed_data, fake_llm, graph_runtime_started, monkeypatch
):
    """失败任务指数退避重试，达到最大次数标记 failed，不伪装成功。"""
    from app.db.session import db_session
    from app.models import AlertEvent, NotificationTask
    from app.notifications.dispatch import send_task
    from app.workers.outbox import claim_pending_jobs, process_job

    monkeypatch.setattr("app.workers.outbox.get_settings", _test_settings)

    with db_session() as session:
        tag = uuid.uuid4().hex[:8]
        assessment = _make_assessment(session, seed_data, tag)
        event = AlertEvent(
            org_id=seed_data["org_id"], alert_no=f"ALERT-R-{tag}",
            elder_id=seed_data["elder_high"],
            assessment_id=assessment.id,
            risk_summary="重试测试", status="APPROVED",
        )
        session.add(event)
        session.flush()
        task = NotificationTask(
            org_id=seed_data["org_id"], alert_event_id=event.id,
            contact_name="测试", channel="webhook",
            recipient="https://nonexistent.invalid.example/hook",
            idempotency_key=f"test-retry-{uuid.uuid4().hex}",
            status="pending", content_snapshot={"subject": "s", "body": "b"},
            max_retries=2,
        )
        session.add(task)
        session.flush()
        session.add(OutboxJob(
            task_type="send_notification",
            payload={"notification_task_id": task.id, "org_id": seed_data["org_id"]},
            unique_key=f"test-retry-job-{uuid.uuid4().hex}",
        ))
        session.flush()
        task_id = task.id

    statuses = []
    for _ in range(3):
        with db_session() as session:
            job_rows = claim_pending_jobs(session, 10)
            for job in job_rows:
                await process_job(session, job)
            session.commit()
        with db_session() as session:
            row = session.get(NotificationTask, task_id)
            statuses.append(row.status)
            row.next_retry_at = datetime.now(UTC) - timedelta(seconds=1)
            session.commit()
        # 重置对应 outbox job 的 run_at 以便下轮领取
        with db_session() as session:
            for job in session.scalars(
                select(OutboxJob).where(
                    OutboxJob.task_type == "send_notification",
                    OutboxJob.status == "pending",
                )
            ):
                job.run_at = datetime.now(UTC) - timedelta(seconds=1)
            session.commit()

    assert statuses[-1] == "failed"
    with db_session() as session:
        row = session.get(NotificationTask, task_id)
        assert row.retry_count >= 2


async def test_sent_task_not_resend(seed_data):
    """已发送任务幂等跳过，不重复发送。"""
    from app.db.session import db_session
    from app.models import AlertEvent, NotificationTask
    from app.notifications.dispatch import send_task

    with db_session() as session:
        tag = uuid.uuid4().hex[:8]
        assessment = _make_assessment(session, seed_data, tag)
        event = AlertEvent(
            org_id=seed_data["org_id"], alert_no=f"ALERT-S-{tag}",
            elder_id=seed_data["elder_high"],
            assessment_id=assessment.id,
            risk_summary="幂等测试", status="NOTIFIED",
        )
        session.add(event)
        session.flush()
        task = NotificationTask(
            org_id=seed_data["org_id"], alert_event_id=event.id,
            contact_name="已发送", channel="email", recipient="x@example.com",
            idempotency_key=f"test-sent-{uuid.uuid4().hex}",
            status="sent", content_snapshot={"subject": "s", "body": "b"},
            sent_at=datetime.now(UTC),
        )
        session.add(task)
        session.flush()
        task_id = task.id

    with db_session() as session:
        row = session.get(NotificationTask, task_id)
        result = await send_task(session, row)
        assert result.status == "sent"
        assert row.retry_count == 0


async def test_sms_unconfigured_explicit(seed_data):
    """短信通道未配置时明确返回 unconfigured，绝不伪装发送成功。"""
    from app.db.session import db_session
    from app.models import AlertEvent, NotificationTask
    from app.notifications.dispatch import send_task

    with db_session() as session:
        tag = uuid.uuid4().hex[:8]
        assessment = _make_assessment(session, seed_data, tag)
        event = AlertEvent(
            org_id=seed_data["org_id"], alert_no=f"ALERT-U-{tag}",
            elder_id=seed_data["elder_high"],
            assessment_id=assessment.id,
            risk_summary="未配置测试", status="APPROVED",
        )
        session.add(event)
        session.flush()
        task = NotificationTask(
            org_id=seed_data["org_id"], alert_event_id=event.id,
            contact_name="短信家属", channel="sms", recipient="13800000000",
            idempotency_key=f"test-sms-{uuid.uuid4().hex}",
            status="pending", content_snapshot={"subject": "s", "body": "b"},
        )
        session.add(task)
        session.flush()
        task_id = task.id

    with db_session() as session:
        row = session.get(NotificationTask, task_id)
        result = await send_task(session, row)
        assert result.status == "unconfigured"
        assert "未配置" in (row.last_error or "")
