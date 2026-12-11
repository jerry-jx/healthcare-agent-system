"""膳食推荐分支节点：加载评估与禁忌 → RAG 检索 → 生成 → 禁忌复核 → 保存。"""
from __future__ import annotations

import time

from sqlalchemy import select

from app.agents.prompts import SAFETY_RULES, build_diet_prompt
from app.agents.schemas import DietPlanOutput
from app.agents.state import AgentState
from app.core.errors import ExternalServiceError
from app.core.logging import get_logger
from app.core.metrics import GRAPH_NODE_LATENCY, RAG_RETRIEVAL
from app.db.session import async_db_session
from app.models import DietPlan, HealthAssessment
from app.services.audit_service import write_audit
from app.services.diet_constraints import build_constraints, has_violation, review_meal_plan, sanitize_text_input
from app.services.embedding_client import embedding_client
from app.rag.retriever import hybrid_retrieve

log = get_logger("graph.diet")


async def run_diet_recommendation(state: AgentState) -> dict:
    started = time.monotonic()
    org_id = state["org_id"]
    user_id = state["user_id"]
    request_id = state["request_id"]
    elder_profile = state.get("elder_profile") or {}
    elder_id = elder_profile.get("id") or state.get("elder_id")

    if not elder_id:
        return {
            "errors": ["膳食推荐需要指定老人（elder_id）"],
            "current_node": "diet_recommendation",
            "finished": True,
            "answer": "请先选择需要生成膳食建议的老人档案。",
        }

    async with async_db_session() as session:
        # 幂等
        existing = session.scalar(
            select(DietPlan).where(
                DietPlan.org_id == org_id, DietPlan.request_id == request_id
            )
        )
        if existing is not None:
            return {
                "current_node": "diet_recommendation",
                "diet_plan": _plan_to_state(existing),
                "answer": "已存在的膳食建议（幂等复用）。",
                "finished": True,
            }

        # 1) 加载档案与最新评估
        from app.models import Elder

        elder = session.get(Elder, elder_id)
        if elder is None or elder.org_id != org_id:
            return {"errors": ["老人档案不存在"], "finished": True}

        assessment = None
        assessment_id = state.get("risk_assessment", {}).get("id") if state.get("risk_assessment") else None
        if assessment_id:
            assessment = session.get(HealthAssessment, assessment_id)
        if assessment is None:
            assessment = session.scalar(
                select(HealthAssessment)
                .where(HealthAssessment.org_id == org_id, HealthAssessment.elder_id == elder_id)
                .order_by(HealthAssessment.created_at.desc())
            )

        # 2) 生成前确定性禁忌过滤
        constraints = build_constraints(
            elder.allergies or [],
            elder.dietary_restrictions or [],
            elder.swallowing_risk,
        )
        forbidden = constraints.forbidden_keywords

        # 3) RAG 检索膳食指南（未配置 embedding 时降级为仅关键词）
        reference_docs: list[dict] = []
        retrieved = None
        try:
            import app.services.embedding_client as _emb_mod

            emb = _emb_mod.embedding_client()
            query = f"老人膳食营养指南 {elder.swallowing_risk} {elder.dietary_restrictions}"
            retrieved = await hybrid_retrieve(session, org_id, query, emb)
            for chunk in retrieved.chunks:
                reference_docs.append({
                    "document_id": chunk.document_id,
                    "title": chunk.document_title,
                    "chunk_id": chunk.chunk_id,
                    "page_or_section": chunk.page_or_section,
                })
            RAG_RETRIEVAL.labels(org=org_id, outcome="hit" if retrieved.chunks else "no_evidence").inc()
        except ExternalServiceError as exc:
            log.warning("diet rag degraded", extra={"ctx": {"error": exc.code}})

        # 4) LLM 生成（未配置时安全失败）
        import app.services.llm_client as _llm_mod

        client = _llm_mod.llm_client()
        if not client.configured:
            return {
                "errors": ["LLM 服务未配置，无法生成膳食建议"],
                "current_node": "diet_recommendation",
                "finished": True,
                "answer": "LLM 服务未配置，无法生成膳食建议，请检查 LLM_API_KEY 配置。",
            }

        prompt = build_diet_prompt(forbidden, elder.swallowing_risk)
        days = state.get("diet_days") or 1
        requirements = sanitize_text_input(state.get("message", ""), 400)
        context_parts = [
            f"老人：{elder.name}",
            f"慢病：{'、'.join(elder.chronic_conditions or []) or '无'}",
            f"禁忌：{'、'.join(constraints.constraint_labels) or '无'}",
            f"最近评估：{assessment.risk_level if assessment else '暂无'}",
            f"需求：{requirements or '常规膳食'}",
            f"天数：{days}",
        ]
        if reference_docs:
            refs = "\n\n".join(
                f"[{r['chunk_id']}] {r['title']}（{r['page_or_section']}）" for r in reference_docs[:5]
            )
            context_parts.append(f"知识库参考片段：\n{refs}")

        try:
            plan_out, meta = await client.structured(
                DietPlanOutput, SAFETY_RULES, prompt + "\n\n" + "\n".join(context_parts),
                agent="diet_recommendation",
            )
        except ExternalServiceError as exc:
            return {
                "errors": [f"膳食生成失败: {exc.message}"],
                "current_node": "diet_recommendation",
                "finished": True,
                "answer": f"膳食建议生成失败：{exc.message}",
            }

        # 5) 生成后禁忌复核（红线：违规内容不得直接返回）
        raw_plan = [day.model_dump() for day in plan_out.plan]
        cleaned_plan, warnings = review_meal_plan(raw_plan, forbidden)
        if has_violation(cleaned_plan, forbidden):
            # 二次校验仍违规 -> 安全失败
            return {
                "errors": ["膳食建议二次校验仍包含禁忌内容，已安全终止"],
                "current_node": "diet_recommendation",
                "finished": True,
                "answer": "膳食建议未通过禁忌校验，已安全终止，请稍后重试或咨询营养师。",
            }

        needs_nutritionist = plan_out.needs_nutritionist or not reference_docs or bool(warnings)

        # 6) 持久化
        plan = DietPlan(
            org_id=org_id,
            elder_id=elder_id,
            assessment_id=assessment.id if assessment else None,
            plan_days=days,
            plan=cleaned_plan,
            reference_docs=reference_docs,
            constraints_snapshot={
                "forbidden_keywords": forbidden,
                "labels": constraints.constraint_labels,
                "warnings": warnings,
            },
            review_status="pending",
            needs_nutritionist=needs_nutritionist,
            model_info={
                "used": True, "model": meta.model,
                "tokens_in": meta.tokens_in, "tokens_out": meta.tokens_out,
                "rag_reranker_used": retrieved.reranker_used if retrieved else False,
            },
            request_id=request_id,
            created_by=user_id,
        )
        session.add(plan)
        session.flush()
        write_audit(
            session, org_id=org_id, user_id=user_id,
            action="diet_plan", resource_type="diet_plan", resource_id=plan.id,
            detail={"summary": plan_out.nutrition_summary or "膳食建议已生成"},
            request_id=request_id,
        )
        GRAPH_NODE_LATENCY.labels(node="diet_recommendation").observe(time.monotonic() - started)

        answer_parts = [f"已生成 {days} 天膳食建议。"]
        if warnings:
            answer_parts.append("禁忌校验修正：" + "；".join(warnings[:3]))
        if needs_nutritionist:
            answer_parts.append("本建议基于有限依据或含自动修正内容，需营养师确认。")
        return {
            "current_node": "diet_recommendation",
            "diet_plan": _plan_to_state(plan),
            "answer": "\n".join(answer_parts),
            "errors": warnings,
            "finished": True,
        }


def _plan_to_state(plan: DietPlan) -> dict:
    return {
        "id": plan.id,
        "plan_days": plan.plan_days,
        "plan": plan.plan,
        "needs_nutritionist": plan.needs_nutritionist,
        "reference_docs": plan.reference_docs,
        "review_status": plan.review_status,
    }
