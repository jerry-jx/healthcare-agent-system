"""风险规则引擎单元测试：全分支覆盖 + 危险症状直接高风险。"""
from __future__ import annotations

from app.services.default_rules import default_rule_set
from app.services.risk_engine import evaluate_risk

RULES = default_rule_set()


def test_low_risk_all_normal():
    result = evaluate_risk(RULES, {
        "systolic": 120, "diastolic": 75, "heart_rate": 70,
        "blood_glucose": 5.5, "temperature": 36.5, "spo2": 98,
    })
    assert result.risk_level == "LOW"
    assert not result.create_alert
    assert not result.data_missing
    assert result.recommend_diet


def test_medium_risk_sbp_160():
    result = evaluate_risk(RULES, {"systolic": 162, "spo2": 98})
    assert result.risk_level == "MEDIUM"
    assert not result.create_alert
    assert any(m.rule_id == "SBP_HIGH_2" for m in result.matched_rules)
    assert "systolic" in result.suggest_recheck


def test_high_risk_sbp_180():
    result = evaluate_risk(RULES, {"systolic": 185, "spo2": 98})
    assert result.risk_level == "HIGH"
    assert result.create_alert
    assert result.need_review


def test_high_risk_spo2_low():
    result = evaluate_risk(RULES, {"spo2": 90})
    assert result.risk_level == "HIGH"
    assert any(m.rule_id == "SPO2_LOW" for m in result.matched_rules)


def test_high_risk_hypoglycemia():
    result = evaluate_risk(RULES, {"blood_glucose": 3.2})
    assert result.risk_level == "HIGH"


def test_danger_symptom_direct_high_without_vitals():
    """红线 4：危险症状不等待 LLM，规则层直接高风险。"""
    result = evaluate_risk(RULES, {}, symptoms_text="老人主诉胸痛，压榨感明显")
    assert result.risk_level == "HIGH"
    assert result.danger_symptom_detected
    assert result.create_alert


def test_danger_symptom_unconscious():
    result = evaluate_risk(RULES, {"spo2": 98}, symptoms_text="发现意识不清叫不醒")
    assert result.risk_level == "HIGH"


def test_medium_symptom_dizzy():
    result = evaluate_risk(RULES, {"spo2": 98}, symptoms_text="晨起头晕，无其他不适")
    assert result.risk_level == "MEDIUM"
    assert any(m.rule_id == "SYM_DIZZY" for m in result.matched_rules)


def test_missing_data_conservative_medium():
    result = evaluate_risk(RULES, {})
    assert result.risk_level == "MEDIUM"
    assert "收缩压" in result.data_missing
    assert "血氧饱和度" in result.data_missing


def test_context_rule_diabetes_high_glucose():
    result = evaluate_risk(
        RULES, {"blood_glucose": 14.0, "spo2": 98},
        elder_context={"chronic_conditions": ["2型糖尿病"]},
    )
    assert result.risk_level == "HIGH"
    assert any(m.rule_id == "CTX_DIABETES_GLU" for m in result.matched_rules)


def test_context_rule_diabetes_normal_glucose_not_hit():
    result = evaluate_risk(
        RULES, {"blood_glucose": 6.0, "spo2": 98},
        elder_context={"chronic_conditions": ["2型糖尿病"]},
    )
    assert not any(m.rule_id == "CTX_DIABETES_GLU" for m in result.matched_rules)


def test_highest_level_wins():
    """多个规则命中时取最高等级。"""
    result = evaluate_risk(RULES, {"systolic": 165, "spo2": 91, "heart_rate": 55})
    assert result.risk_level == "HIGH"


def test_invalid_values_treated_safely():
    """异常输入安全处理，不抛异常。"""
    result = evaluate_risk(RULES, {"systolic": "abc", "spo2": None})
    assert result.risk_level in ("MEDIUM", "HIGH")
