"""RAG 单元与集成测试：解析/分块/检索/引用校验/文档隔离。"""
from __future__ import annotations

import hashlib

import pytest

from app.rag.ingest import chunk_sections, parse_document
from app.rag.pipeline import validate_citations
from app.rag.retriever import RetrievalResult, RetrievedChunk, hybrid_retrieve


def test_parse_markdown_sections():
    raw = "# 标题一\n内容A\n\n# 标题二\n内容B".encode("utf-8")
    sections = parse_document("md", raw)
    assert len(sections) == 2
    assert sections[0][0] == "标题一"


def test_parse_txt():
    raw = "纯文本内容第一段\n\n第二段内容".encode("utf-8")
    sections = parse_document("txt", raw)
    assert sections[0][0] == "正文"
    assert "第二段" in sections[0][1]


def test_chunk_overlap():
    long_text = "这是一段很长的测试文本。" * 80
    chunks = chunk_sections([("正文", long_text)], chunk_size=200, overlap=40)
    assert len(chunks) > 1
    assert all(len(c[1]) <= 260 for c in chunks)


def _make_chunk(chunk_id: str, title: str = "演示文档") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id, document_id="doc-1", document_title=title,
        version_no=1, content="内容", page_or_section="第1页",
    )


def test_validate_citations_accepts_real_chunks():
    retrieval = RetrievalResult(chunks=[_make_chunk("c1"), _make_chunk("c2")])
    valid, invalid = validate_citations([{"chunk_id": "c1"}], retrieval)
    assert len(valid) == 1 and valid[0]["chunk_id"] == "c1"
    assert invalid == []


def test_validate_citations_rejects_fabricated():
    retrieval = RetrievalResult(chunks=[_make_chunk("c1")])
    valid, invalid = validate_citations(
        [{"chunk_id": "fabricated-id"}], retrieval
    )
    assert valid == []
    assert len(invalid) == 1


async def test_hybrid_retrieve_org_isolation(seed_data, fake_embedding):
    """机构B用户检索不到机构A文档。"""
    from app.db.session import db_session
    from app.models import Document, DocumentChunk

    with db_session() as session:
        doc = Document(
            org_id=seed_data["org_id"], title="机构A政策", doc_type="md",
            version_no=1, status="ready", content_hash="hash-a",
            source="测试", uploaded_by=seed_data["users"]["care_a"],
        )
        session.add(doc)
        session.flush()
        content = "护理等级评定分为自理、半护理、全护理三个等级（演示口径）。"
        session.add(DocumentChunk(
            org_id=seed_data["org_id"], document_id=doc.id, chunk_index=0,
            content=content, content_hash=hashlib.sha256(content.encode()).hexdigest(),
            embedding=fake_embedding._embed_one(content), page_or_section="正文",
        ))
        session.flush()

        result_a = await hybrid_retrieve(session, seed_data["org_id"], "护理等级评定", fake_embedding)
        assert len(result_a.chunks) >= 1
        assert result_a.chunks[0].document_title == "机构A政策"

        result_b = await hybrid_retrieve(session, seed_data["org_b_id"], "护理等级评定", fake_embedding)
        assert len(result_b.chunks) == 0  # 机构B检索不到


async def test_no_evidence_refusal(seed_data, fake_llm, fake_embedding, graph_runtime_started):
    """检索不到依据时明确拒答，不调用 LLM 编造。"""
    from app.db.session import db_session
    from app.models import Document

    with db_session() as session:
        doc = Document(
            org_id=seed_data["org_id"], title="无关文档", doc_type="md",
            version_no=1, status="ready", content_hash="hash-no",
            source="测试", uploaded_by=seed_data["users"]["care_a"],
        )
        session.add(doc)
        session.flush()

    import uuid

    request_id = uuid.uuid4().hex
    state = {
        "request_id": request_id, "org_id": seed_data["org_id"],
        "user_id": seed_data["users"]["care_a"], "session_id": request_id,
        "message": "完全不相关的太空问题", "intent": "policy_qa",
    }
    result = await graph_runtime_started.run(state, thread_id=request_id)
    assert result["finished"]
    assert "未找到相关依据" in (result.get("answer") or "")
    assert result.get("citations") == []
