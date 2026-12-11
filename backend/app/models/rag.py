"""文档、分块（向量/全文）、RAG 问答记录模型。"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import get_settings
from app.db.base import Base, TimestampMixin, UuidPkMixin

DOC_STATUS = ("uploaded", "parsing", "indexing", "ready", "failed", "disabled")


class EmbeddingType(TypeDecorator):
    """方言自适应向量列：PostgreSQL 用 pgvector，SQLite 退化为 JSON。

    load_dialect_impl 在编译时动态解析，因此 dim 跟随运行时配置。
    """

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):  # noqa: ANN001
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(get_settings().embedding_dim))
        return dialect.type_descriptor(JSON())


class Document(Base, UuidPkMixin, TimestampMixin):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_doc_org_status", "org_id", "status"),
        Index("ix_doc_org_hash", "org_id", "content_hash"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(20), nullable=False)  # pdf|docx|txt|md
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="uploaded", nullable=False)
    source: Mapped[str | None] = mapped_column(String(300), nullable=True)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(32), nullable=True)


class DocumentChunk(Base, UuidPkMixin):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_chunk_doc", "document_id", "chunk_index"),
        Index("ix_chunk_org", "org_id"),
    )

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    document_id: Mapped[str] = mapped_column(String(32), ForeignKey("documents.id"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding: Mapped[list | None] = mapped_column(EmbeddingType, nullable=True)
    page_or_section: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="indexed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class RagQuery(Base, UuidPkMixin):
    __tablename__ = "rag_queries"
    __table_args__ = (Index("ix_ragq_org_time", "org_id", "created_at"),)

    org_id: Mapped[str] = mapped_column(String(32), ForeignKey("organizations.id"), nullable=False)
    conversation_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    citations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    retrieved_chunk_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    answer_with_evidence: Mapped[bool] = mapped_column(default=False, nullable=False)
    model_info: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
