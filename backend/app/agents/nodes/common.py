"""图公共节点：validate_request → load_context → intent_router。

意图识别：规则优先 + LLM 兜底；无法识别走 clarify。
"""
from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import select

from app.agents.prompts import INTENT_PROMPT, SAFETY_RULES
from app.agents.schemas import IntentResult
from app.agents.state import AgentState
from app.core.errors import ExternalServiceError, PermissionDenied
from app.db.session import async_db_session
from app.models import Elder, ElderFamilyBinding, User
from app.services.diet_constraints import sanitize_text_input

# ---- 规则意图识别 ----
INTENT_KEYWORDS = {
    "policy_qa": ["政策", "补贴", "规定", "规范", "标准", "指南", "流程", "怎么办手续",
                  "护理等级", "文件", "办法", "条例", "申请条件"],
    "diet_recommendation": ["膳食", "吃什么", "菜单", "饮食", "食谱", "营养", "三餐", "做饭"],
    "health_assessment": ["评估", "风险", "血压", "血糖", "心率", "体温", "血氧",
                          "体征", "健康状况", "正常吗", "偏高", "偏低"],
    "notification": ["通知", "告知", "发送", "提醒家属", "联系家属", "跟进事件"],
}

ELDER_HINT_PATTERNS = [
    r"老人\s*([A-Za-z0-9\u4e00-\u9fff]{2,12})",
    r"([王李张刘陈杨赵黄周吴徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤][\u4e00-\u9fff]{1,3})",
]


def rule_intent(message: str) -> tuple[str, float]:
    text = message.lower()
    best_intent, best_score = "unknown", 0.0
    for intent, keywords in INTENT_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > best_score:
            best_intent, best_score = intent, float(score)
    if best_score == 0:
        return "unknown", 0.0
    return best_intent, min(best_score / 3, 1.0)


def extract_elder_hint(message: str) -> str | None:
    for pattern in ELDER_HINT_PATTERNS:
        match = re.search(pattern, message)
        if match:
            return match.group(1)
    return None


def _elder_profile_dict(elder: Elder) -> dict:
    return {
        "id": elder.id,
        "name": elder.name,
        "allergies": elder.allergies,
        "dietary_restrictions": elder.dietary_restrictions,
        "swallowing_risk": elder.swallowing_risk,
        "chronic_conditions": elder.chronic_conditions,
    }


async def validate_request(state: AgentState) -> dict:
    message = sanitize_text_input(state.get("message", ""), 4000)
    if not message.strip() and not state.get("resume"):
        return {"errors": ["消息为空"], "finished": True, "answer": "请输入您的需求。"}
    return {
        "current_node": "validate_request",
        "message": message,
        "created_at": datetime.now(UTC).isoformat(),
        "updated_at": datetime.now(UTC).isoformat(),
    }


async def load_context(state: AgentState) -> dict:
    """加载机构/老人上下文与权限校验。"""
    org_id = state["org_id"]
    user_id = state["user_id"]
    elder_id = state.get("elder_id")
    elder_hint = state.get("elder_hint") or extract_elder_hint(state.get("message", ""))
    errors: list[str] = []

    async with async_db_session() as session:
        user = session.get(User, user_id)
        if user is None or user.org_id != org_id or not user.is_active:
            raise PermissionDenied("用户不存在、未激活或不属于当前机构")

        elder_profile = None
        if elder_id:
            elder = session.get(Elder, elder_id)
            if elder is None or elder.org_id != org_id or elder.deleted_at is not None:
                errors.append("老人档案不存在或不属于当前机构")
            else:
                if user.role == "FAMILY":
                    bound = session.scalar(
                        select(ElderFamilyBinding).where(
                            ElderFamilyBinding.user_id == user_id,
                            ElderFamilyBinding.elder_id == elder_id,
                        )
                    )
                    if bound is None:
                        raise PermissionDenied("家属未绑定该老人，无法访问")
                elder_profile = _elder_profile_dict(elder)
        elif elder_hint:
            hinted = session.scalar(
                select(Elder).where(
                    Elder.org_id == org_id,
                    Elder.name.like(f"%{elder_hint}%"),
                    Elder.deleted_at.is_(None),
                )
            )
            if hinted is not None:
                if user.role == "FAMILY":
                    bound = session.scalar(
                        select(ElderFamilyBinding).where(
                            ElderFamilyBinding.user_id == user_id,
                            ElderFamilyBinding.elder_id == hinted.id,
                        )
                    )
                    if bound is None:
                        hinted = None
                if hinted is not None:
                    elder_profile = _elder_profile_dict(hinted)

    return {
        "current_node": "load_context",
        "elder_profile": elder_profile,
        "errors": errors,
    }


async def intent_router_node(state: AgentState) -> dict:
    """规则优先，LLM 兜底。显式指定 intent 时直接使用。"""
    explicit = state.get("intent")
    if explicit and explicit in ("health_assessment", "diet_recommendation", "policy_qa", "notification", "unknown"):
        return {"current_node": "intent_router", "intent": explicit}

    message = state.get("message", "")
    intent, score = rule_intent(message)
    if intent != "unknown" and score >= 0.34:
        return {"current_node": "intent_router", "intent": intent}

    # LLM 兜底（未配置或失败时安全降级为澄清）
    import app.services.llm_client as _llm_mod

    client = _llm_mod.llm_client()
    if client.configured:
        try:
            result, _ = await client.structured(
                IntentResult,
                SAFETY_RULES,
                INTENT_PROMPT + f"\n\n用户消息：{message}",
                agent="intent",
            )
            return {"current_node": "intent_router", "intent": result.intent}
        except ExternalServiceError:
            pass
    return {"current_node": "intent_router", "intent": "unknown"}
