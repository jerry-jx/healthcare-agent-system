"""引用校验与 RAG 索引流水线。

- 引用校验：确保回答中引用的分块确实参与了本次检索召回。
- 索引：解析 -> 分块 -> embedding -> 落库；文档状态机完整可追踪。
"""
from __future__ import annotations

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ExternalServiceError, ValidationError
from app.core.logging import get_logger
from app.models import Document, DocumentChunk, RagQuery
from app.rag.ingest import chunk_sections, parse_document
from app.rag.retriever import RetrievalResult, RetrievedChunk

log = get_logger("rag")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_citations(
    citations: list[dict], retrieval: RetrievalResult
) -> tuple[list[dict], list[dict]]:
    """返回 (valid_citations, invalid_citations)。

    引用必须满足：chunk_id 在本次召回集合内；文档属于检索结果。
    LLM 编造的引用一律剔除。
    """
    valid_ids = {c.chunk_id for c in retrieval.chunks}
    valid, invalid = [], []
    seen = set()
    for cite in citations:
        chunk_id = str(cite.get("chunk_id", ""))
        if chunk_id in valid_ids and chunk_id not in seen:
            chunk = next((c for c in retrieval.chunks if c.chunk_id == chunk_id), None)
            if chunk is not None:
                valid.append({
                    "document_id": chunk.document_id,
                    "title": chunk.document_title,
                    "version_no": chunk.version_no,
                    "page_or_section": chunk.page_or_section,
                    "chunk_id": chunk.chunk_id,
                    "score": chunk.reranker_score if chunk.reranker_score is not None else chunk.final_score,
                })
                seen.add(chunk_id)
        else:
            invalid.append(cite)
    return valid, invalid


async def index_document(
    session: Session,
    document: Document,
    raw: bytes,
    embedding_client,
    *,
    org_id: str,
) -> Document:
    """解析->分块->向量化->入库。失败时文档状态置 failed 并保存错误信息。"""
    settings = get_settings()
    document.status = "parsing"
    session.flush()
    try:
        doc_type = (document.doc_type or "txt").lower()
        sections = parse_document(doc_type, raw)
        chunks = chunk_sections(sections, settings.rag_chunk_size, settings.rag_chunk_overlap)
        if not chunks:
            raise ValidationError("文档解析结果为空")
        document.status = "indexing"
        session.flush()

        texts = [c[1] for c in chunks]
        if embedding_client.configured:
            vectors = await embedding_client.embed(texts)
        else:
            vectors = [None] * len(texts)

        # 重建分块（版本内重索引）
        for old in session.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == document.id)
        ):
            session.delete(old)
        for idx, ((label, text), vec) in enumerate(zip(chunks, vectors, strict=True)):
            session.add(DocumentChunk(
                org_id=org_id,
                document_id=document.id,
                chunk_index=idx,
                content=text,
                content_hash=content_hash(text),
                embedding=vec,
                page_or_section=label,
            ))
        document.chunk_count = len(chunks)
        document.status = "ready"
        document.error = None
        session.flush()
        log.info("document indexed", extra={"ctx": {"doc_id": document.id, "chunks": len(chunks)}})
    except (ValidationError, ExternalServiceError, Exception) as exc:  # noqa: BLE001
        document.status = "failed"
        document.error = f"{type(exc).__name__}: {exc}"[:500]
        session.flush()
        if isinstance(exc, (ValidationError, ExternalServiceError)):
            raise
        raise ExternalServiceError(f"文档索引失败: {type(exc).__name__}", code="INDEX_FAILED") from exc
    return document


def save_rag_query(
    session: Session,
    *,
    org_id: str,
    question: str,
    answer: str | None,
    citations: list,
    retrieval: RetrievalResult,
    model_info: dict,
    conversation_id: str | None = None,
) -> RagQuery:
    return RagQuery(
        org_id=org_id,
        conversation_id=conversation_id,
        question=question,
        answer=answer,
        citations=citations,
        retrieved_chunk_ids=[c.chunk_id for c in retrieval.chunks],
        answer_with_evidence=bool(citations),
        model_info=model_info,
    )


def snippet_for(content: str, query: str, max_len: int = 120) -> str:
    """截取与查询最相关的片段作为引用摘要。"""
    tokens = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9]+", query)
    pos = -1
    for token in tokens[:8]:
        pos = content.find(token)
        if pos >= 0:
            break
    if pos < 0:
        pos = 0
    start = max(0, pos - 30)
    snippet = content[start:start + max_len]
    return ("…" if start > 0 else "") + snippet + ("…" if start + max_len < len(content) else "")


def citations_with_snippets(
    valid_citations: list[dict], chunks: list[RetrievedChunk], query: str
) -> list[dict]:
    chunk_map = {c.chunk_id: c for c in chunks}
    out = []
    for cite in valid_citations:
        item = dict(cite)
        chunk = chunk_map.get(cite["chunk_id"])
        if chunk is not None:
            item["snippet"] = snippet_for(chunk.content, query)
        out.append(item)
    return out
