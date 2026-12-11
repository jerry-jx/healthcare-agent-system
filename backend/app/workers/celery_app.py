"""Celery 生产任务（task_broker=celery 时启用，需 Redis）。

本地/开发默认走 outbox worker；生产 docker-compose 提供 Redis 后启用 Celery。
Celery worker 是同步进程，内部用 asyncio.run 桥接异步发送逻辑。
"""
from __future__ import annotations

import asyncio

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings


def make_celery() -> Celery:
    settings = get_settings()
    app = Celery(
        "healthcare",
        broker=settings.redis_url,
        backend=settings.redis_url,
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="Asia/Shanghai",
        task_track_started=True,
        worker_concurrency=settings.celery_worker_concurrency,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        beat_schedule={
            "escalate-pending-alerts": {
                "task": "app.workers.celery_app.escalate_pending_alerts",
                "schedule": crontab(minute="*/5"),
            }
        },
    )
    return app


celery_app = make_celery()


@celery_app.task(bind=True)
def send_notification_task(self, notification_task_id: str) -> str:  # noqa: ANN001
    """异步发送通知（带重试）。幂等由 NotificationTask.status/idempotency_key 保证。"""
    from app.db.session import async_db_session
    from app.models import AlertEvent, NotificationTask
    from app.notifications.dispatch import aggregate_event_status, send_task

    async def _run() -> str:
        async with async_db_session() as session:
            task = session.get(NotificationTask, notification_task_id)
            if task is None:
                return "task_not_found"
            if task.status == "sent":
                return "already_sent"
            await send_task(session, task)
            event = session.get(AlertEvent, task.alert_event_id)
            if event is not None:
                aggregate_event_status(session, event)
            return f"{notification_task_id} -> {task.status}"

    return asyncio.run(_run())


@celery_app.task
def escalate_pending_alerts() -> int:
    from app.workers.outbox import handle_escalate_alerts

    async def _run() -> int:
        from app.db.session import async_db_session

        async with async_db_session() as session:
            return await handle_escalate_alerts(session, {})

    return asyncio.run(_run())


@celery_app.task
def index_document_task(document_id: str, org_id: str, file_path: str) -> str:
    from pathlib import Path

    from app.rag.pipeline import index_document
    from app.services.embedding_client import embedding_client

    async def _run() -> str:
        from app.db.session import async_db_session
        from app.models import Document

        async with async_db_session() as session:
            document = session.get(Document, document_id)
            if document is None:
                return "not_found"
            raw = Path(file_path).read_bytes()
            await index_document(session, document, raw, embedding_client(), org_id=org_id)
            return f"{document_id} indexed ({document.chunk_count})"

    return asyncio.run(_run())
