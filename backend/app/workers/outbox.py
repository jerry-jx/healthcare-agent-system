"""任务队列抽象：outbox（本地/默认，DB 轮询）与 Celery（生产，需 Redis）双模式。

- outbox worker 是独立可靠队列：持久化、重试、幂等键，不是 BackgroundTasks。
- 生产配置 task_broker=celery 时使用 Celery worker。
"""
from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.metrics import OUTBOX_BACKLOG
from app.db.session import db_session, get_session_factory
from app.models import AlertEvent, OutboxJob

log = get_logger("workers.outbox")


async def handle_send_notification(session, payload: dict) -> str:
    """发送单个通知任务并聚合事件状态。返回任务结果描述。"""
    from app.notifications.dispatch import aggregate_event_status, send_task
    from app.models import NotificationTask

    task = session.get(NotificationTask, payload["notification_task_id"])
    if task is None:
        return "任务不存在，跳过"
    if task.status == "sent":
        return "已发送（幂等跳过）"
    await send_task(session, task)
    event = session.get(AlertEvent, task.alert_event_id)
    if event is not None:
        status = aggregate_event_status(session, event)
        log.info("event aggregate", extra={"ctx": {"alert": event.alert_no, "status": status}})
    return f"通知任务 {task.id} -> {task.status}"


def _reschedule_send_job(session, job: OutboxJob) -> None:
    """发送失败需重试：job 保持 pending 并按任务 next_retry_at 到期重跑。"""
    from datetime import UTC, datetime

    from app.models import NotificationTask

    task_id = (job.payload or {}).get("notification_task_id")
    task = session.get(NotificationTask, task_id) if task_id else None
    if task is None:
        return
    if task.status == "pending" and task.retry_count < task.max_retries:
        job.status = "pending"
        job.run_at = task.next_retry_at or datetime.now(UTC)
    elif task.status in ("failed", "unconfigured"):
        job.status = "failed"
        job.last_error = task.last_error
    # sent / sending -> done
    else:
        job.status = "done"


async def handle_index_document(session, payload: dict) -> str:
    from app.rag.pipeline import index_document
    from app.models import Document
    from app.services.embedding_client import embedding_client

    document = session.get(Document, payload["document_id"])
    if document is None:
        return "文档不存在"
    raw = payload.get("raw")
    if raw is None:
        import os
        from pathlib import Path

        path = Path(document.file_path or "")
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {path}")
        raw = path.read_bytes()
    await index_document(session, document, raw, embedding_client(), org_id=payload.get("org_id", document.org_id))
    return f"文档 {document.id} 索引完成 ({document.chunk_count} 分块)"


async def handle_escalate_alerts(session, payload: dict) -> str:
    """超时未复核事件升级提醒。"""
    settings = get_settings()
    threshold = datetime.now(UTC) - timedelta(minutes=settings.alert_escalation_timeout_minutes)
    pending = list(session.scalars(
        select(AlertEvent).where(
            AlertEvent.status == "PENDING_REVIEW",
            AlertEvent.created_at < threshold,
            AlertEvent.escalated_at.is_(None),
        )
    ))
    for event in pending:
        event.escalated_at = datetime.now(UTC)
        log.warning("alert escalation", extra={"ctx": {"alert_no": event.alert_no}})
    return f"升级提醒 {len(pending)} 个事件"


HANDLERS = {
    "send_notification": handle_send_notification,
    "index_document": handle_index_document,
    "escalate_alerts": handle_escalate_alerts,
}


async def process_job(session, job: OutboxJob) -> None:
    handler = HANDLERS.get(job.task_type)
    if handler is None:
        job.status = "failed"
        job.last_error = f"未知任务类型 {job.task_type}"
        session.add(job)
        return
    try:
        result = await handler(session, job.payload)
        if job.task_type == "send_notification":
            # 发送任务按通知任务结果决定是否重排
            _reschedule_send_job(session, job)
            if job.status == "pending":
                log.info("send job rescheduled", extra={"ctx": {"result": result}})
        else:
            job.status = "done"
        log.info("outbox job done", extra={"ctx": {"type": job.task_type, "result": result}})
    except Exception as exc:  # noqa: BLE001
        job.retry_count += 1
        job.last_error = f"{type(exc).__name__}: {exc}"[:400]
        if job.retry_count >= job.max_retries:
            job.status = "failed"
            log.error("outbox job failed final", extra={"ctx": {"type": job.task_type, "error": job.last_error}})
        else:
            job.status = "pending"
            backoff = min(get_settings().notification_backoff_base_seconds * (2 ** job.retry_count), 600)
            job.run_at = datetime.now(UTC) + timedelta(seconds=backoff)
            log.warning("outbox job retry", extra={"ctx": {"type": job.task_type, "retry": job.retry_count}})
    session.add(job)


def claim_pending_jobs(session, limit: int = 20) -> list[OutboxJob]:
    """领取到期任务（简单行级标记，单进程安全；多实例部署建议 SELECT FOR UPDATE）。"""
    jobs = list(session.scalars(
        select(OutboxJob)
        .where(OutboxJob.status == "pending", OutboxJob.run_at <= datetime.now(UTC))
        .order_by(OutboxJob.run_at)
        .limit(limit)
    ))
    return jobs


async def run_outbox_worker_once(max_jobs: int = 20) -> int:
    """处理一批到期任务（测试与单步调试用）。"""
    factory = get_session_factory()
    session = factory()
    processed = 0
    try:
        jobs = claim_pending_jobs(session, max_jobs)
        for job in jobs:
            await process_job(session, job)
            processed += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return processed


class OutboxWorker:
    """独立后台 worker 线程/协程：轮询 outbox_jobs 表。"""

    def __init__(self, interval_seconds: float = 2.0) -> None:
        self.interval = interval_seconds
        self._task: asyncio.Task | None = None
        self._stopped = asyncio.Event()

    async def _loop(self) -> None:
        while not self._stopped.is_set():
            try:
                await run_outbox_worker_once()
            except Exception as exc:  # noqa: BLE001
                log.error("outbox worker error", extra={"ctx": {"error": str(exc)[:200]}})
            try:
                await asyncio.wait_for(self._stopped.wait(), timeout=self.interval)
            except TimeoutError:
                pass

    def start(self) -> None:
        if self._task is None:
            self._stopped.clear()
            self._task = asyncio.create_task(self._loop())
            log.info("outbox worker started", extra={"ctx": {"interval": self.interval}})

    async def stop(self) -> None:
        self._stopped.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._task = None
            log.info("outbox worker stopped")
