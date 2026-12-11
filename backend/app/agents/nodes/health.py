"""健康评估分支节点：加载体征 → 规则评估 → LLM 解释 → 结构化校验 → 风险路由。

安全红线：
- 风险等级由规则引擎决定，LLM 叙述不参与定级。
- 持久化含规则版本、输入快照与模型信息，request_id 幂等。
"""
from __future__ import annotations

import time

from sqlalchemy import select

from app.agents.prompts import ASSESSMENT_PROMPT, SAFETY_RULES
from app.agents.schemas import AssessmentNarrative
from app.agents.state import AgentState
from app.core.errors import ExternalServiceError, NotFound
from app.core.logging import get_logger
from app.core.metrics import GRAPH_NODE_LATENCY
from app.db.session import async_db_session
from app.models import Elder, HealthAssessment, RiskRuleVersion, VitalSign
from app.services.audit_service import write_audit
from app.services.risk_engine import RuleSet, evaluate_risk
from app.services.vital_service import vitals_to_dict

log = get_logger("graph.health")

DEFAULT_DANGER_MESSAGE = (
    "识别到危险症状，建议立即联系医护人员或拨打当地急救服务，不要等待其他评估结果。"
)


def load_active_rule_set(session, org_id: str) -> RuleSet | None:
    rv = session.scalar(
        select(RiskRuleVersion)
        .where(RiskRuleVersion.org_id == org_id, RiskRuleVersion.status == "active")
        .order_by(RiskRuleVersion.version_no.desc())
    )
    if rv is None:
        return None
    rules = rv.rules or {}
    danger_keywords = rules.get("danger_keywords")
    if danger_keywords is None:
        from app.services.risk_engine import DEFAULT_DANGER_SYMPTOMS

        danger_keywords = DEFAULT_DANGER_SYMPTOMS
    return RuleSet(
        version_no=rv.version_no,
        rule_version_id=rv.id,
        metric_rules=rules.get("metric_rules", []),
        symptom_rules=rules.get("symptom_rules", []),
        context_rules=rules.get("context_rules", []),
        danger_keywords=danger_keywords,
        danger_message=rules.get("danger_message", DEFAULT_DANGER_MESSAGE),
    )


async def run_health_assessment(state: AgentState) -> dict:
    """健康评估主节点。"""
    started = time.monotonic()
    org_id = state["org_id"]
    user_id = state["user_id"]
    request_id = state["request_id"]
    elder_profile = state.get("elder_profile") or {}
    elder_id = elder_profile.get("id") or state.get("elder_id")

    if not elder_id:
        return {
            "errors": ["健康评估需要指定老人（elder_id）"],
            "current_node": "health_assessment",
            "finished": True,
            "answer": "请先选择需要评估的老人档案。",
        }

    async with async_db_session() as session:
        vital: VitalSign | None = None
        vital_ids = state.get("vital_sign_ids") or []
        if vital_ids:
            vital = session.get(VitalSign, vital_ids[0])
            if vital is not None and vital.org_id != org_id:
                raise NotFound("体征记录不存在")
        else:
            vital = session.scalar(
                select(VitalSign)
                .where(VitalSign.org_id == org_id, VitalSign.elder_id == elder_id)
                .order_by(VitalSign.measured_at.desc())
            )

        # 幂等：相同 request_id 已有评估则直接复用
        existing = session.scalar(
            select(HealthAssessment).where(
                HealthAssessment.org_id == org_id,
                HealthAssessment.request_id == request_id,
            )
        )
        if existing is not None:
            return {
                "current_node": "health_assessment",
                "risk_assessment": _assessment_to_state(existing),
                "answer": existing.risk_summary,
                "finished": False,
            }

        vitals_dict = vitals_to_dict([vital] if vital else [])
        rule_set = load_active_rule_set(session, org_id)
        if rule_set is None:
            from app.services.default_rules import default_rule_set

            rule_set = default_rule_set()

        elder = session.get(Elder, elder_id)
        elder_context = {
            "chronic_conditions": elder.chronic_conditions if elder else [],
            "recommend_diet": True,
        }
        symptoms_text = state.get("message", "")

        # 1) 确定性规则评估（红线：先于任何 LLM 调用）
        evaluation = evaluate_risk(rule_set, vitals_dict, symptoms_text, elder_context)

        # 2) LLM 仅整理叙述（未配置时安全降级，不影响评估结果）
        narrative = ""
        errors_out: list[str] = []
        model_info: dict = {"used": False}
        import app.services.llm_client as _llm_mod

        client = _llm_mod.llm_client()
        if client.configured:
            try:
                rule_payload = evaluation.model_dump_json()
                result, meta = await client.structured(
                    AssessmentNarrative,
                    SAFETY_RULES,
                    ASSESSMENT_PROMPT + f"\n\n规则引擎结果：\n{rule_payload}",
                    agent="health_assessment",
                )
                narrative = result.narrative
                # 红线：LLM 叙述中不得改写风险等级；叙述仅为解释
                model_info = {
                    "used": True,
                    "model": meta.model,
                    "tokens_in": meta.tokens_in,
                    "tokens_out": meta.tokens_out,
                    "retries": meta.retries,
                    "role": "narrative_only",
                }
            except ExternalServiceError as exc:
                narrative = ""
                model_info = {"used": False, "error": exc.message}
                errors_out = [f"LLM 叙述生成失败（评估结果不受影响）: {exc.code}"]
        else:
            model_info = {"used": False, "reason": "LLM_NOT_CONFIGURED"}

        # 3) 持久化（风险等级只来自规则）
        assessment = HealthAssessment(
            org_id=org_id,
            elder_id=elder_id,
            vital_sign_id=vital.id if vital else None,
            risk_level=evaluation.risk_level,
            risk_summary=evaluation.risk_summary,
            abnormal_metrics=[a.model_dump() for a in evaluation.abnormal_metrics],
            matched_rules=[m.model_dump() for m in evaluation.matched_rules],
            rule_version_id=rule_set.rule_version_id,
            data_missing=evaluation.data_missing,
            suggested_actions=evaluation.suggested_actions,
            recommend_diet=evaluation.recommend_diet,
            create_alert=evaluation.create_alert,
            need_review=evaluation.need_review,
            confidence=0.85 if model_info.get("used") else 0.6,
            llm_narrative=narrative or None,
            input_snapshot={
                "vitals": vitals_dict,
                "symptoms": symptoms_text[:500],
                "rule_version": rule_set.version_no,
                "elder_context": {"chronic_conditions": elder_context["chronic_conditions"]},
            },
            model_info=model_info,
            request_id=request_id,
            created_by=user_id,
        )
        session.add(assessment)
        session.flush()

        # 更新老人缓存风险等级
        if elder is not None:
            elder.latest_risk_level = evaluation.risk_level

        write_audit(
            session,
            org_id=org_id,
            user_id=user_id,
            action="health_assessment",
            resource_type="health_assessment",
            resource_id=assessment.id,
            detail={"risk_level": evaluation.risk_level, "summary": evaluation.risk_summary},
            request_id=request_id,
        )

        GRAPH_NODE_LATENCY.labels(node="health_assessment").observe(time.monotonic() - started)

        answer = narrative if narrative else evaluation.risk_summary
        return {
            "current_node": "health_assessment",
            "risk_assessment": _assessment_to_state(assessment),
            "answer": answer,
            "errors": errors_out,
            "finished": False,
        }


def _assessment_to_state(assessment: HealthAssessment) -> dict:
    return {
        "id": assessment.id,
        "risk_level": assessment.risk_level,
        "risk_summary": assessment.risk_summary,
        "matched_rules": assessment.matched_rules,
        "abnormal_metrics": assessment.abnormal_metrics,
        "data_missing": assessment.data_missing,
        "suggested_actions": assessment.suggested_actions,
        "recommend_diet": assessment.recommend_diet,
        "create_alert": assessment.create_alert,
        "need_review": assessment.need_review,
        "llm_narrative": assessment.llm_narrative,
        "confidence": float(assessment.confidence),
        "rule_version_id": assessment.rule_version_id,
    }
