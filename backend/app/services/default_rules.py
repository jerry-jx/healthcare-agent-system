"""演示默认风险规则集。阈值仅用于软件演示，非临床标准。"""
from __future__ import annotations

from app.services.risk_engine import (
    DEFAULT_DANGER_MESSAGE,
    DEFAULT_DANGER_SYMPTOMS,
    ContextRule,
    MetricRule,
    RuleSet,
    SymptomRule,
)

DEFAULT_RULES_DICT: dict = {
    "metric_rules": [
        {
            "id": "SBP_HIGH_3", "metric": "systolic", "op": "gte", "value": 180,
            "level": "HIGH", "message": "收缩压严重偏高（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "SBP_HIGH_2", "metric": "systolic", "op": "gte", "value": 160,
            "level": "MEDIUM", "message": "收缩压偏高（演示阈值），建议复测并加强观察",
        },
        {
            "id": "SBP_LOW", "metric": "systolic", "op": "lte", "value": 90,
            "level": "HIGH", "message": "收缩压过低（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "DBP_HIGH_2", "metric": "diastolic", "op": "gte", "value": 110,
            "level": "MEDIUM", "message": "舒张压偏高（演示阈值），建议复测",
        },
        {
            "id": "DBP_HIGH_3", "metric": "diastolic", "op": "gte", "value": 120,
            "level": "HIGH", "message": "舒张压严重偏高（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "HR_FAST", "metric": "heart_rate", "op": "gte", "value": 120,
            "level": "MEDIUM", "message": "心率偏快（演示阈值），建议复测",
        },
        {
            "id": "HR_VFAST", "metric": "heart_rate", "op": "gte", "value": 150,
            "level": "HIGH", "message": "心率严重偏快（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "HR_SLOW", "metric": "heart_rate", "op": "lte", "value": 45,
            "level": "HIGH", "message": "心率过缓（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "GLU_HIGH", "metric": "blood_glucose", "op": "gte", "value": 16.7,
            "level": "HIGH", "message": "血糖严重偏高（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "GLU_MID", "metric": "blood_glucose", "op": "gte", "value": 11.1,
            "level": "MEDIUM", "message": "血糖偏高（演示阈值），建议复测并记录饮食",
        },
        {
            "id": "GLU_LOW", "metric": "blood_glucose", "op": "lte", "value": 3.9,
            "level": "HIGH", "message": "血糖过低（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "TEMP_FEVER", "metric": "temperature", "op": "gte", "value": 38.5,
            "level": "MEDIUM", "message": "体温偏高（演示阈值），建议复测并观察",
        },
        {
            "id": "TEMP_HIGH_FEVER", "metric": "temperature", "op": "gte", "value": 39.5,
            "level": "HIGH", "message": "体温严重偏高（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "TEMP_LOW", "metric": "temperature", "op": "lte", "value": 35.0,
            "level": "HIGH", "message": "体温过低（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "SPO2_LOW", "metric": "spo2", "op": "lte", "value": 92,
            "level": "HIGH", "message": "血氧饱和度偏低（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "SPO2_MID", "metric": "spo2", "op": "lte", "value": 95,
            "level": "MEDIUM", "message": "血氧饱和度轻度偏低（演示阈值），建议复测",
        },
    ],
    "symptom_rules": [
        {
            "id": "SYM_DANGER_SET", "level": "HIGH",
            "keywords": DEFAULT_DANGER_SYMPTOMS,
            "message": DEFAULT_DANGER_MESSAGE,
        },
        {
            "id": "SYM_DIZZY", "level": "MEDIUM",
            "keywords": ["头晕", "眩晕", "乏力明显", "跌倒", "摔倒"],
            "message": "出现头晕或跌倒描述，建议护理观察并复测生命体征",
        },
        {
            "id": "SYM_URGENT_MILD", "level": "MEDIUM",
            "keywords": ["恶心", "呕吐", "食欲明显下降", "尿量减少"],
            "message": "出现消化道或排泄异常描述，建议护理关注",
        },
    ],
    "context_rules": [
        {
            "id": "CTX_DIABETES_GLU", "chronic_keyword": "糖尿", "metric": "blood_glucose",
            "op": "gte", "value": 13.9, "level": "HIGH",
            "message": "糖尿病老人血糖明显偏高（演示阈值），建议立即联系医护人员",
        },
        {
            "id": "CTX_HBP_SBP", "chronic_keyword": "高血", "metric": "systolic",
            "op": "gte", "value": 150, "level": "MEDIUM",
            "message": "高血压老人收缩压偏高（演示阈值），建议复测并遵医嘱观察",
        },
    ],
    "danger_keywords": DEFAULT_DANGER_SYMPTOMS,
    "danger_message": DEFAULT_DANGER_MESSAGE,
}


def default_rule_set() -> RuleSet:
    return RuleSet(
        version_no=1,
        rule_version_id=None,
        metric_rules=[MetricRule(**r) for r in DEFAULT_RULES_DICT["metric_rules"]],
        symptom_rules=[SymptomRule(**r) for r in DEFAULT_RULES_DICT["symptom_rules"]],
        context_rules=[ContextRule(**r) for r in DEFAULT_RULES_DICT["context_rules"]],
        danger_keywords=DEFAULT_DANGER_SYMPTOMS,
        danger_message=DEFAULT_DANGER_MESSAGE,
    )
