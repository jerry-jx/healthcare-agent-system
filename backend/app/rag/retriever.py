"""混合检索：向量相似度 + 关键词全文召回 + 可选 Reranker。

- PostgreSQL：pgvector 余弦距离 + to_tsvector/to_tsquery 全文。
- SQLite（开发/测试）：Python 余弦相似度 + LIKE 关键词召回。
- 未配置 Reranker 时绝不假装已执行，结果带 reranker_used 标记。
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from sqlalchemy import select, text as sql_text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ExternalServiceError
from app.models import Document, DocumentChunk

STOPWORDS = {"的", "了", "和", "是", "在", "与", "或", "及", "对", "为", "如何", "什么", "怎么", "哪些", "吗", "呢", "请问"}


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    version_no: int
    content: str
    page_or_section: str | None
    vector_score: float | None = None
    keyword_score: float | None = None
    final_score: float = 0.0
    reranker_score: float | None = None


@dataclass
class RetrievalResult:
    chunks: list[RetrievedChunk] = field(default_factory=list)
    reranker_used: bool = False
    embedding_used: bool = False


def _tokenize(query: str) -> list[str]:
    """简易中文分词：2-gram + 英数词。"""
    tokens: list[str] = []
    for word in re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+", query):
        if re.match(r"^[A-Za-z0-9]+$", word):
            tokens.append(word.lower())
        else:
            if len(word) <= 3 and word not in STOPWORDS:
                tokens.append(word)
            for i in range(len(word) - 1):
                bigram = word[i:i + 2]
                if bigram not in STOPWORDS:
                    tokens.append(bigram)
    return list(dict.fromkeys(tokens))[:24]


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _keyword_score(query: str, content: str) -> float:
    tokens = _tokenize(query)
    if not tokens:
        return 0.0
    hits = sum(1 for t in tokens if t in content)
    return hits / len(tokens)


def _search_sqlite(
    session: Session,
    org_id: str,
    query_embedding: list[float],
    tokens: list[str],
    candidate_k: int,
) -> list[RetrievedChunk]:
    stmt = (
        select(DocumentChunk, Document)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.org_id == org_id,
            Document.status == "ready",
            DocumentChunk.status == "indexed",
        )
    )
    rows = session.execute(stmt).all()
    scored: list[RetrievedChunk] = []
    for chunk, doc in rows:
        vec_score = None
        if chunk.embedding:
            vec_score = max(0.0, _cosine(query_embedding, chunk.embedding))
        kw_score = max((_keyword_score(t, chunk.content) for t in tokens), default=0.0)
        rc = RetrievedChunk(
            chunk_id=chunk.id,
            document_id=doc.id,
            document_title=doc.title,
            version_no=doc.version_no,
            content=chunk.content,
            page_or_section=chunk.page_or_section,
            vector_score=vec_score,
            keyword_score=kw_score,
        )
        rc.final_score = max(vec_score or 0.0, kw_score)
        scored.append(rc)
    scored.sort(key=lambda c: c.final_score, reverse=True)
    return scored[:candidate_k]


def _search_postgres(
    session: Session,
    org_id: str,
    query_embedding: list[float],
    tokens: list[str],
    candidate_k: int,
) -> list[RetrievedChunk]:
    """pgvector + tsvector 混合召回（原生 SQL）。"""
    embedding_literal = "[" + ",".join(f"{x:.6f}" for x in query_embedding) + "]"
    ts_query = " | ".join(tokens) or "空"
    sql = sql_text("""
        SELECT c.id AS chunk_id, c.content, c.page_or_section,
               d.id AS document_id, d.title, d.version_no,
               1 - (c.embedding <=> :emb::vector) AS vector_score,
               ts_rank(c.tsv, to_tsquery('simple', :tsq)) AS keyword_score
        FROM document_chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE c.org_id = :org
          AND d.status = 'ready'
          AND c.status = 'indexed'
          AND (c.tsv @@ to_tsquery('simple', :tsq) OR c.embedding IS NOT NULL)
        ORDER BY GREATEST(COALESCE(1 - (c.embedding <=> :emb::vector), 0),
                          ts_rank(c.tsv, to_tsquery('simple', :tsq))) DESC
        LIMIT :k
    """)
    rows = session.execute(sql, {"emb": embedding_literal, "tsq": ts_query, "org": org_id, "k": candidate_k}).all()
    out = []
    for row in rows:
        rc = RetrievedChunk(
            chunk_id=str(row.chunk_id),
            document_id=str(row.document_id),
            document_title=row.title,
            version_no=int(row.version_no),
            content=row.content,
            page_or_section=row.page_or_section,
            vector_score=float(row.vector_score) if row.vector_score is not None else None,
            keyword_score=float(row.keyword_score) if row.keyword_score is not None else None,
        )
        rc.final_score = max(rc.vector_score or 0.0, rc.keyword_score or 0.0)
        out.append(rc)
    return out


async def _rerank(query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """调用 Reranker API（OpenAI 兼容 /rerank 或硅基流动风格）。"""
    settings = get_settings()
    if not (settings.reranker_enabled and settings.reranker_api_key and settings.reranker_model):
        return chunks  # 未配置：不执行也不假装执行
    import httpx

    url = settings.reranker_base_url.rstrip("/")
    if not url.endswith("/rerank"):
        url += "/rerank"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {settings.reranker_api_key}"},
                json={
                    "model": settings.reranker_model,
                    "query": query,
                    "documents": [c.content[:1500] for c in chunks],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("results", data if isinstance(data, list) else [])
            for item in results:
                idx = int(item.get("index", -1))
                score = item.get("relevance_score", item.get("score"))
                if 0 <= idx < len(chunks) and score is not None:
                    chunks[idx].reranker_score = float(score)
                    chunks[idx].final_score = float(score)
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise ExternalServiceError(
            f"Reranker 调用失败: {type(exc).__name__}", code="RERANKER_ERROR"
        ) from exc
    chunks.sort(key=lambda c: c.final_score, reverse=True)
    return chunks


async def hybrid_retrieve(
    session: Session,
    org_id: str,
    query: str,
    embedding_client,
    *,
    top_k: int | None = None,
    similarity_threshold: float | None = None,
) -> RetrievalResult:
    """主检索入口。返回带 reranker_used / embedding_used 标记的结果。"""
    settings = get_settings()
    top_k = top_k or settings.rag_top_k
    threshold = similarity_threshold if similarity_threshold is not None else settings.rag_similarity_threshold
    candidate_k = top_k * settings.rag_candidate_multiplier

    tokens = _tokenize(query)
    result = RetrievalResult()

    query_embedding: list[float] | None = None
    if embedding_client.configured:
        query_embedding = await embedding_client.embed_query(query)
        result.embedding_used = True

    if get_settings().is_sqlite:
        candidates = _search_sqlite(session, org_id, query_embedding or [], tokens, candidate_k)
    else:
        candidates = _search_postgres(session, org_id, query_embedding or [], tokens, candidate_k)

    # 无 embedding 时仅用关键词分数
    if not result.embedding_used:
        for c in candidates:
            c.final_score = c.keyword_score or 0.0

    if settings.reranker_enabled:
        candidates = await _rerank(query, candidates)
        result.reranker_used = settings.reranker_enabled and settings.reranker_api_key != ""

    # 阈值过滤：rerank 优先用 reranker 分数
    selected: list[RetrievedChunk] = []
    for c in candidates:
        score = c.reranker_score if c.reranker_score is not None else c.final_score
        if score >= threshold:
            selected.append(c)
        if len(selected) >= top_k:
            break

    result.chunks = selected
    return result
