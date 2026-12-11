"""膳食禁忌校验单元测试。"""
from __future__ import annotations

from app.services.diet_constraints import (
    build_constraints,
    has_violation,
    review_meal_plan,
)


def test_seafood_allergy_keywords():
    constraints = build_constraints(allergies=["海鲜"], dietary_restrictions=[])
    assert "虾" in constraints.forbidden_keywords
    assert "蟹" in constraints.forbidden_keywords
    assert "鱼" in constraints.forbidden_keywords


def test_specific_allergy_egg():
    constraints = build_constraints(allergies=["鸡蛋"], dietary_restrictions=[])
    assert "蛋羹" in constraints.forbidden_keywords


def test_free_text_allergy():
    constraints = build_constraints(allergies=["芒果"], dietary_restrictions=[])
    assert "芒果" in constraints.forbidden_keywords


def test_diabetes_restriction():
    constraints = build_constraints(allergies=[], dietary_restrictions=["糖尿病饮食"])
    assert "白糖" in constraints.forbidden_keywords


def test_swallowing_high_risk():
    constraints = build_constraints(allergies=[], dietary_restrictions=[], swallowing_risk="high")
    assert "坚果" in constraints.forbidden_keywords


def test_review_removes_violating_meals():
    plan = [{
        "day": 1,
        "meals": [
            {"meal_type": "lunch", "name": "清蒸鲈鱼", "ingredients": ["鲈鱼", "姜丝"], "substitutes": []},
            {"meal_type": "dinner", "name": "番茄炒蛋", "ingredients": ["番茄", "鸡蛋"], "substitutes": []},
        ],
    }]
    cleaned, warnings = review_meal_plan(plan, ["鱼", "虾"])
    assert len(warnings) == 1
    names = [m["name"] for m in cleaned[0]["meals"]]
    assert "清蒸鲈鱼" not in names
    assert "番茄炒蛋" in names


def test_review_replaces_all_violating_day():
    plan = [{
        "day": 1,
        "meals": [{"meal_type": "lunch", "name": "虾仁豆腐", "ingredients": ["虾"], "substitutes": ["虾皮汤"]}],
    }]
    cleaned, warnings = review_meal_plan(plan, ["虾"])
    meals = cleaned[0]["meals"]
    assert meals[0]["meal_type"] == "replacement"
    assert "需营养师确认" in meals[0]["nutrition_note"]


def test_has_violation_detects_hidden_ingredient():
    plan = [{"day": 1, "meals": [{"name": "海鲜粥", "ingredients": ["大米"], "substitutes": []}]}]
    assert has_violation(plan, ["海鲜"])


def test_clean_plan_no_violation():
    plan = [{"day": 1, "meals": [{"name": "白粥", "ingredients": ["大米"], "substitutes": []}]}]
    assert not has_violation(plan, ["虾", "蟹"])


def test_empty_constraints_passthrough():
    plan = [{"day": 1, "meals": [{"name": "清蒸鲈鱼"}]}]
    cleaned, warnings = review_meal_plan(plan, [])
    assert cleaned == plan
    assert warnings == []
