"""高风险事件、复核、通知任务与尝试模型。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UuidPkMixin

ALERT_STATUS = (
    "PENDING_REVIEW", "APPROVED", "REJECTED",
    "NOTIFYING", "NOTIFIED", "PARTIALLY_FAILED", "FAILED", "CLOSED",
)
NOTIFY_STATUS = ("pending", "sending", "sent", "failed", "unconfigured")
CHANNELS = ("email", "webhook", "sms")


class AlertEvent(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "alert_events"
    __table_args__ = (
        UniqueConstraint("org_id", "assessment_id", name="uq_alert_org_assessment"),  # 幂等：一个评估一个事件
        Index("ix_alert_org_status", "org_id", "status"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    alert_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    elder_id: Mapped[str] = mapped_column(String(32), ForeignKey("elders.id"), nullable=False)
    assessment_id: Mapped[str] = mapped_column(String(32), ForeignKey("health_assessments.id"), nullable=False)
    risk_summary: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW", nullable=False)
    assignee_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # LangGraph checkpoint
    created_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AlertReview(Base, UuidPkMixin):
    __tablename__ = "alert_reviews"
    __table_args__ = (Index("ix_reviews_event", "alert_event_id"),)

    alert_event_id: Mapped[str] = mapped_column(String(32), ForeignKey("alert_events.id"), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # approve | reject
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )


class NotificationTask(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "notification_tasks"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_notify_idem"),
        Index("ix_notify_org_status", "org_id", "status"),
        Index("ix_notify_event", "alert_event_id"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    alert_event_id: Mapped[str] = mapped_column(String(32), ForeignKey("alert_events.id"), nullable=False)
    contact_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    contact_name: Mapped[str] = mapped_column(String(80), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # email | webhook | sms
    recipient: Mapped[str] = mapped_column(String(300), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    content_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationAttempt(Base, UuidPkMixin):
    __tablename__ = "notification_attempts"
    __table_args__ = (Index("ix_attempts_task", "notification_task_id"),)

    notification_task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("notification_tasks.id"), nullable=False
    )
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)  # sent | failed | unconfigured
    provider_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
