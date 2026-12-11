"""会话、消息、Agent 运行记录模型。"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UuidPkMixin


class Conversation(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conv_org_user", "org_id", "user_id"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("users.id"), nullable=False)
    elder_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(120), default="新会话", nullable=False)
    agent_type: Mapped[str] = mapped_column(String(30), default="orchestrator", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)  # active | archived


class Message(Base, UuidPkMixin):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_msg_conv_seq", "conversation_id", "seq"),)

    conversation_id: Mapped[str] = mapped_column(String(32), ForeignKey("conversations.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # citations/agent/request_id 等


class AgentRun(Base, UuidPkMixin):
    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_runs_org_time", "org_id", "created_at"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    intent: Mapped[str | None] = mapped_column(String(30), nullable=True)
    current_node: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="running", nullable=False)
    error_info: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    tokens_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    thread_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
