"""政策问答分支节点：混合检索 → 可选重排 → 生成 → 引用校验 → 保存。"""
from __future__ import annotations

import time

from app.agents.prompts import QA_PROMPT, SAFETY_RULES
from app.agents.schemas import QaAnswer
from app.agents.state import AgentState
from app.core.errors import ExternalServiceError
from app.core.logging import get_logger
from app.core.metrics import GRAPH_NODE_LATENCY, RAG_RETRIEVAL
from app.db.session import async_db_session
from app.rag.pipeline import citations_with_snippets, save_rag_query, validate_citations
from app.rag.retriever import hybrid_retrieve
from app.services.embedding_client import embedding_client

log = get_logger("graph.qa")


async def run_policy_qa(state: AgentState) -> dict:
    started = time.monotonic()
    org_id = state["org_id"]
    user_id = state["user_id"]
    request_id = state["request_id"]
    question = state.get("message", "")

    async with async_db_session() as session:
        # 1) 混合检索（机构权限过滤在 retriever 内完成）
        import app.services.embedding_client as _emb_mod

        emb = _emb_mod.embedding_client()
        retrieval = await hybrid_retrieve(session, org_id, question, emb)
        RAG_RETRIEVAL.labels(org=org_id, outcome="hit" if retrieval.chunks else "no_evidence").inc()

        # 2) 无依据：明确拒答，不调用 LLM 编造
        if not retrieval.chunks:
            answer_text = "知识库中未找到相关依据，无法可靠回答该问题。建议咨询机构管理人员或查阅原始政策文件。"
            rq = save_rag_query(
                session, org_id=org_id, question=question, answer=answer_text,
                citations=[], retrieval=retrieval,
                model_info={"used": False, "reason": "NO_EVIDENCE"},
            )
            session.add(rq)
            session.flush()
            GRAPH_NODE_LATENCY.labels(node="policy_qa").observe(time.monotonic() - started)
            return {
                "current_node": "policy_qa",
                "answer": answer_text,
                "citations": [],
                "retrieved_chunks": [],
                "finished": True,
            }

        # 3) LLM 生成（带引用约束）
        from app.services.llm_client import ExternalServiceError, llm_client

        client = llm_client()
        if not client.configured:
            # LLM 未配置：降级为直接返回检索片段摘要（明确标注为检索结果，非生成回答）
            snippet_answer = (
                "LLM 服务未配置，无法生成总结回答。以下是知识库中检索到的相关片段：\n\n"
                + "\n\n".join(
                    f"【{c.document_title}（{c.page_or_section}）】\n{c.content[:300]}"
                    for c in retrieval.chunks[:3]
                )
            )
            return {
                "current_node": "policy_qa",
                "answer": snippet_answer,
                "citations": citations_with_snippets(
                    [{"chunk_id": c.chunk_id, "document_id": c.document_id,
                      "title": c.document_title, "version_no": c.version_no,
                      "page_or_section": c.page_or_section} for c in retrieval.chunks[:3]],
                    retrieval.chunks, question,
                ),
                "retrieved_chunks": [c.chunk_id for c in retrieval.chunks],
                "errors": ["LLM_NOT_CONFIGURED：返回的是检索片段，非生成回答"],
                "finished": True,
            }

        context = "\n\n".join(
            f"[分块ID:{c.chunk_id}] 文档《{c.document_title}》v{c.version_no} {c.page_or_section or ''}\n{c.content}"
            for c in retrieval.chunks
        )
        prompt = f"问题：{question}\n\n参考文档片段：\n{context}"
        try:
            qa_out, meta = await client.structured(
                QaAnswer, SAFETY_RULES, QA_PROMPT + "\n\n" + prompt,
                agent="policy_qa",
            )
        except ExternalServiceError as exc:
            return {
                "errors": [f"问答生成失败: {exc.message}"],
                "current_node": "policy_qa",
                "finished": True,
                "answer": f"问答服务暂时不可用（{exc.code}），请稍后重试。",
            }

        # 4) 引用校验：引用分块必须确实参与本次召回
        raw_citations = [
            {"chunk_id": cid} for cid in qa_out.cited_chunk_ids
        ]
        valid, invalid = validate_citations(raw_citations, retrieval)
        if invalid:
            log.info("invalid citations dropped", extra={"ctx": {"count": len(invalid), "request_id": request_id}})

        # 模型声称有依据但没有有效引用 -> 拒答保护
        if qa_out.has_evidence and not valid:
            answer_text = "知识库中未找到可靠依据，无法确认答案准确性。建议咨询机构管理人员。"
            citations: list[dict] = []
        else:
            answer_text = qa_out.answer
            citations = citations_with_snippets(valid, retrieval.chunks, question)

        # 5) 持久化问答记录（引用快照独立保存，文档更新不影响历史回答）
        rq = save_rag_query(
            session, org_id=org_id, question=question, answer=answer_text,
            citations=citations, retrieval=retrieval,
            model_info={
                "used": True, "model": meta.model,
                "tokens_in": meta.tokens_in, "tokens_out": meta.tokens_out,
                "reranker_used": retrieval.reranker_used,
                "embedding_used": retrieval.embedding_used,
                "dropped_citations": len(invalid),
            },
        )
        session.add(rq)
        session.flush()
        GRAPH_NODE_LATENCY.labels(node="policy_qa").observe(time.monotonic() - started)

        return {
            "current_node": "policy_qa",
            "answer": answer_text,
            "citations": citations,
            "retrieved_chunks": [c.chunk_id for c in retrieval.chunks],
            "finished": True,
        }
