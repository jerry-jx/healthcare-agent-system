"""LLM 结构化输出 schema（Pydantic v2）。风险等级字段由规则结果覆盖，LLM 不可改变。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class IntentResult(BaseModel):
    """意图识别输出（规则优先 + LLM 兜底）。"""

    intent: str = Field(
        pattern="^(health_assessment|diet_recommendation|policy_qa|notification|unknown)$"
    )
    elder_hint: str | None = None
    confidence: float = Field(default=0.5, ge=0, le=1)


class AssessmentNarrative(BaseModel):
    """健康评估的 LLM 叙述：仅解释规则结果，不允许输出诊断结论。"""

    narrative: str = Field(min_length=10)
    care_suggestions: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.8, ge=0, le=1)


class MealItem(BaseModel):
    meal_type: str = Field(pattern="^(breakfast|lunch|dinner|snack)$")
    name: str
    ingredients: list[str] = Field(default_factory=list)
    portion: str | None = None
    substitutes: list[str] = Field(default_factory=list)
    nutrition_note: str | None = None
    warnings: list[str] = Field(default_factory=list)


class DietDayPlan(BaseModel):
    day: int = Field(ge=1, le=7)
    meals: list[MealItem] = Field(min_length=1)


class DietPlanOutput(BaseModel):
    plan: list[DietDayPlan] = Field(min_length=1)
    nutrition_summary: str | None = None
    needs_nutritionist: bool = False
    references_chunk_ids: list[str] = Field(default_factory=list)


class QaAnswer(BaseModel):
    answer: str = Field(min_length=2)
    cited_chunk_ids: list[str] = Field(default_factory=list)
    has_evidence: bool = Field(default=False)


class AlertNotificationDraft(BaseModel):
    """批准后通知内容草稿（敏感字段由系统过滤，不直接外发原文）。"""

    summary_for_family: str = Field(min_length=5)
    care_instructions: list[str] = Field(default_factory=list)
