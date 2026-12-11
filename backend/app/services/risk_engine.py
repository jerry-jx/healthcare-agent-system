"""确定性风险规则引擎（医疗安全红线核心）。

- 规则来自 risk_rule_versions 表，代码化、配置化、版本化。
- 危险症状关键词直接判 HIGH，不经过 LLM。
- LLM 只能解释规则输出，不能修改风险等级。
- 演示阈值仅用于软件演示，非临床标准。
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

LEVEL_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}

# 明显危险描述关键词（红线：规则层直接提升为高风险）
DEFAULT_DANGER_SYMPTOMS = [
    "胸痛", "胸口疼", "胸闷压榨", "意识不清", "意识丧失", "昏迷", "叫不醒",
    "严重呼吸困难", "喘不上气", "呼吸停止", "抽搐", "偏瘫", "口齿不清",
    "大出血", "呕血", "心跳骤停",
]
DEFAULT_DANGER_MESSAGE = "识别到危险症状，建议立即联系医护人员或拨打当地急救服务，不要等待其他评估结果。"

METRIC_LABELS = {
    "systolic": "收缩压",
    "diastolic": "舒张压",
    "heart_rate": "心率",
    "blood_glucose": "血糖",
    "temperature": "体温",
    "spo2": "血氧饱和度",
}


class MetricRule(BaseModel):
    id: str
    metric: str  # systolic/diastolic/heart_rate/blood_glucose/temperature/spo2
    op: str  # gte | lte | in_range
    value: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    level: str = Field(pattern="^(LOW|MEDIUM|HIGH)$")
    message: str


class SymptomRule(BaseModel):
    id: str
    keywords: list[str]
    level: str = Field(pattern="^(LOW|MEDIUM|HIGH)$")
    message: str


class ContextRule(BaseModel):
    """基于老人上下文的规则（慢病+体征组合等）。"""

    id: str
    chronic_keyword: str  # 命中慢病标签关键词
    metric: str | None = None
    op: str | None = None
    value: float | None = None
    level: str = Field(pattern="^(LOW|MEDIUM|HIGH)$")
    message: str


class RuleSet(BaseModel):
    version_no: int = 0
    rule_version_id: str | None = None
    metric_rules: list[MetricRule] = Field(default_factory=list)
    symptom_rules: list[SymptomRule] = Field(default_factory=list)
    context_rules: list[ContextRule] = Field(default_factory=list)
    danger_keywords: list[str] = Field(default_factory=lambda: list(DEFAULT_DANGER_SYMPTOMS))
    danger_message: str = DEFAULT_DANGER_MESSAGE


class MatchedRule(BaseModel):
    rule_id: str
    rule_type: str  # metric | symptom | context | danger_symptom
    level: str
    message: str


class AbnormalMetric(BaseModel):
    metric: str
    label: str
    value: float | int | None
    level: str
    message: str


class RiskEvaluation(BaseModel):
    """规则引擎输出。风险等级以规则结果为准，LLM 不可覆盖。"""

    risk_level: str
    risk_summary: str
    matched_rules: list[MatchedRule]
    abnormal_metrics: list[AbnormalMetric]
    data_missing: list[str]
    danger_symptom_detected: bool = False
    suggest_recheck: list[str] = Field(default_factory=list)  # 需复测的项目
    suggested_actions: list[str] = Field(default_factory=list)
    create_alert: bool = False
    need_review: bool = False
    recommend_diet: bool = False

    @property
    def max_level(self) -> int:
        return LEVEL_ORDER[self.risk_level]


def _metric_ok(value: float, rule: MetricRule) -> bool:
    if rule.op == "gte":
        return value >= (rule.value or 0)
    if rule.op == "lte":
        return value <= (rule.value or 0)
    if rule.op == "in_range":
        lo = rule.min_value if rule.min_value is not None else float("-inf")
        hi = rule.max_value if rule.max_value is not None else float("inf")
        return not (lo <= value <= hi)  # 超出安全范围视为异常
    return False


def _safe_float(value) -> float | None:
    """异常输入安全转换（None/非法字符串返回 None，由数据缺失逻辑兜底）。"""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


REQUIRED_METRICS = ["systolic", "diastolic", "heart_rate", "blood_glucose", "temperature", "spo2"]


def evaluate_risk(
    rule_set: RuleSet,
    vitals: dict[str, float | int | None],
    symptoms_text: str | None = None,
    elder_context: dict[str, Any] | None = None,
) -> RiskEvaluation:
    """纯确定性评估。任何异常输入都安全降级为 MEDIUM 起步（宁可误报不可漏报）。"""
    elder_context = elder_context or {}
    matched: list[MatchedRule] = []
    abnormal: list[AbnormalMetric] = []
    data_missing: list[str] = []
    recheck: list[str] = []

    # 1) 指标规则
    for rule in rule_set.metric_rules:
        value = _safe_float(vitals.get(rule.metric))
        if value is None:
            label = METRIC_LABELS.get(rule.metric, rule.metric)
            if rule.metric in REQUIRED_METRICS and label not in data_missing:
                data_missing.append(label)
            continue
        if _metric_ok(value, rule):
            matched.append(MatchedRule(
                rule_id=rule.id, rule_type="metric", level=rule.level, message=rule.message
            ))
            abnormal.append(AbnormalMetric(
                metric=rule.metric, label=METRIC_LABELS.get(rule.metric, rule.metric),
                value=value, level=rule.level, message=rule.message,
            ))
            if rule.metric not in recheck:
                recheck.append(rule.metric)

    # 2) 危险症状：直接判 HIGH，不等待 LLM（红线 4）
    danger_hit = False
    text = symptoms_text or ""
    for rule in rule_set.symptom_rules:
        if any(kw in text for kw in rule.keywords):
            matched.append(MatchedRule(
                rule_id=rule.id, rule_type="symptom", level=rule.level, message=rule.message
            ))
            if rule.level == "HIGH":
                danger_hit = True

    if not danger_hit:
        for kw in rule_set.danger_keywords:
            if kw in text:
                matched.append(MatchedRule(
                    rule_id="DANGER_SYMPTOM", rule_type="danger_symptom",
                    level="HIGH", message=rule_set.danger_message,
                ))
                danger_hit = True
                break

    # 3) 上下文规则（慢病 + 体征）
    chronic: list[str] = elder_context.get("chronic_conditions") or []
    chronic_text = " ".join(str(c) for c in chronic)
    for rule in rule_set.context_rules:
        if rule.chronic_keyword and rule.chronic_keyword not in chronic_text:
            continue
        if rule.metric is not None:
            value = _safe_float(vitals.get(rule.metric))
            if value is None:
                continue
            stub = MetricRule(
                id=rule.id, metric=rule.metric, op=rule.op or "gte", value=rule.value,
                level=rule.level, message=rule.message,
            )
            if not _metric_ok(value, stub):
                continue
        matched.append(MatchedRule(
            rule_id=rule.id, rule_type="context", level=rule.level, message=rule.message
        ))

    # 4) 汇总最高等级
    levels = [m.level for m in matched]
    if levels:
        risk_level = max(levels, key=lambda lv: LEVEL_ORDER[lv])
    elif data_missing:
        # 关键数据缺失时保守处理为 MEDIUM，提示补测
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    if danger_hit:
        risk_level = "HIGH"

    summary_parts: list[str] = []
    if abnormal:
        summary_parts.append(
            "异常指标：" + "；".join(f"{a.label} {a.value}（{a.message}）" for a in abnormal)
        )
    if danger_hit:
        summary_parts.append(rule_set.danger_message)
    if data_missing:
        summary_parts.append("缺失数据：" + "、".join(data_missing) + "，建议补测。")
    if not summary_parts:
        summary_parts.append("各项指标均在演示规则范围内，未见异常。")

    create_alert = risk_level == "HIGH"
    actions: list[str] = []
    if risk_level == "HIGH":
        actions.append(rule_set.danger_message if danger_hit else "建议立即联系医护人员复评")
        actions.append("等待护理人员或机构管理员复核后再执行后续操作")
    elif risk_level == "MEDIUM":
        actions.append("按建议时间复测异常或缺失的指标")
        actions.append("加强日常护理观察并记录变化")
        if elder_context.get("recommend_diet", True):
            actions.append("可继续生成个性化膳食建议")
    else:
        actions.append("保持常规健康监测")

    return RiskEvaluation(
        risk_level=risk_level,
        risk_summary="".join(summary_parts) if risk_level == "HIGH" else "\n".join(summary_parts),
        matched_rules=matched,
        abnormal_metrics=abnormal,
        data_missing=data_missing,
        danger_symptom_detected=danger_hit,
        suggest_recheck=recheck,
        suggested_actions=actions,
        create_alert=create_alert,
        need_review=create_alert,
        recommend_diet=risk_level in ("LOW", "MEDIUM"),
    )
