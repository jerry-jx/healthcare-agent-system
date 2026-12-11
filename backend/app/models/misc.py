"""反馈、审计、幂等键、outbox 任务模型。"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UuidPkMixin

FEEDBACK_TARGETS = ("assessment", "diet_plan", "qa", "alert")


class Feedback(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "feedback"
    __table_args__ = (Index("ix_feedback_org_target", "org_id", "target_type", "target_id"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # adopt | modify | reject
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditLog(Base, UuidPkMixin):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_org_time", "org_id", "created_at"),
        Index("ix_audit_user", "user_id"),
    )

    org_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip: Mapped[str | None] = mapped_column(String(50), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class IdempotencyKey(Base, UuidPkMixin):
    __tablename__ = "idempotency_keys"

    org_id: Mapped[str] = mapped_column(String(32), nullable=False)
    scope: Mapped[str] = mapped_column(String(40), nullable=False)  # assessment|diet|alert|notify|chat
    idem_key: Mapped[str] = mapped_column(String(120), nullable=False)
    result_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    __table_args__ = (Index("ix_idem_lookup", "org_id", "scope", "idem_key", unique=True),)


class OutboxJob(Base, UuidPkMixin, TimestampMixin):
    """数据库驱动的可靠任务队列（生产可切 Celery+Redis）。"""

    __tablename__ = "outbox_jobs"
    __table_args__ = (
        Index("ix_outbox_status_runat", "status", "run_at"),
    )

    task_type: Mapped[str] = mapped_column(String(40), nullable=False)  # send_notification|escalate_alert|index_document
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    unique_key: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
