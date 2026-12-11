"""膳食禁忌校验（确定性代码，LLM 不可绕过）。

- 生成前：把过敏源/饮食禁忌映射为食材黑名单，注入提示词并预过滤。
- 生成后：对每个菜品/食材/替换项逐项复核；违规内容移除并标注，绝不直接返回。
"""
from __future__ import annotations

import re

from pydantic import BaseModel

# 禁忌类别 -> 食材关键词（可扩展，机构也可通过老人档案自由文本补充）
CONSTRAINT_KEYWORDS: dict[str, list[str]] = {
    "海鲜": ["虾", "蟹", "鱼", "海鲜", "贝", "海带", "紫菜", "鳕鱼", "三文鱼",
             "金枪鱼", "鱿鱼", "章鱼", "蛤", "蛏", "鲍鱼", "海参", "牡蛎", "扇贝", "鱼汤", "鱼油"],
    "糖尿病": ["白糖", "冰糖", "红糖", "蜂蜜", "蔗糖", "果酱", "甜点", "蛋糕", "含糖饮料", "糖浆"],
    "高血压": ["腌", "咸菜", "咸鱼", "腊肉", "火腿", "酱菜", "腐乳", "高盐"],
    "痛风": ["动物内脏", "肝", "肾", "脑花", "浓肉汤", "啤酒", "海鲜", "沙丁鱼", "凤尾鱼"],
    "吞咽困难": ["坚果", "整粒豆", "汤圆", "年糕", "硬糖", "果冻", "大块肉", "藕粉圆子"],
    "肾病": ["杨桃", "高蛋白"],
    "辛辣刺激": ["辣椒", "花椒", "芥末", "生蒜", "生葱", "酒"],
}

# 常见过敏源文本 -> 食材关键词映射
ALLERGY_KEYWORDS: dict[str, list[str]] = {
    "海鲜": ["虾", "蟹", "鱼", "贝", "海带", "紫菜", "鱿鱼", "蛤", "蛏", "鲍鱼", "海参", "牡蛎", "扇贝"],
    "虾": ["虾", "虾皮", "虾仁", "虾米"],
    "蟹": ["蟹", "蟹黄", "蟹肉"],
    "鱼": ["鱼", "鱼汤", "鱼油", "鱼丸"],
    "鸡蛋": ["鸡蛋", "蛋羹", "蛋糕", "蛋黄", "蛋白", "蛋花"],
    "牛奶": ["牛奶", "奶酪", "芝士", "奶油", "奶粉", "酸奶", "黄油"],
    "花生": ["花生", "花生油", "花生酱"],
    "大豆": ["豆腐", "豆浆", "豆干", "黄豆", "毛豆", "豆芽", "豆制品"],
    "坚果": ["核桃", "杏仁", "腰果", "榛子", "开心果", "松子", "板栗"],
    "小麦": ["面条", "馒头", "饺子皮", "面包", "饼干", "面粉", "麦片"],
    "芒果": ["芒果"],
}


class ConstraintResult(BaseModel):
    forbidden_keywords: list[str]
    constraint_labels: list[str]


def build_constraints(
    allergies: list[str],
    dietary_restrictions: list[str],
    swallowing_risk: str = "none",
) -> ConstraintResult:
    """把老人档案的过敏/禁忌/吞咽风险转成食材黑名单关键词集合。"""
    keywords: set[str] = set()
    labels: list[str] = []

    for allergy in allergies:
        text = str(allergy).strip()
        if not text:
            continue
        labels.append(f"过敏源:{text}")
        matched = False
        for key, kws in ALLERGY_KEYWORDS.items():
            if key in text or text in key:
                keywords.update(kws)
                matched = True
        if not matched:
            # 自由文本过敏源：把过敏源词本身作为禁用关键词
            keywords.add(text)

    for restriction in dietary_restrictions:
        text = str(restriction).strip()
        if not text:
            continue
        labels.append(f"饮食禁忌:{text}")
        hit = False
        for key, kws in CONSTRAINT_KEYWORDS.items():
            if key in text:
                keywords.update(kws)
                hit = True
        if not hit:
            keywords.add(text)

    if swallowing_risk == "high":
        keywords.update(CONSTRAINT_KEYWORDS["吞咽困难"])
        labels.append("吞咽风险:高")

    return ConstraintResult(
        forbidden_keywords=sorted(keywords),
        constraint_labels=labels,
    )


def _hit_keywords(text: str, keywords: list[str]) -> list[str]:
    return [kw for kw in keywords if kw and kw in str(text)]


def review_meal_plan(
    plan: list[dict],
    forbidden_keywords: list[str],
) -> tuple[list[dict], list[str]]:
    """生成后复核。返回 (清洗后的 plan, 警告列表)。

    违规菜品/食材被确定性移除；若某餐所有菜品违规，填入保守替代项。
    """
    if not forbidden_keywords:
        return plan, []
    warnings: list[str] = []
    cleaned: list[dict] = []

    for day in plan:
        new_day = dict(day)
        meals = []
        for meal in day.get("meals", []):
            hits = list(_hit_keywords(meal.get("name", ""), forbidden_keywords))
            for ingredient in meal.get("ingredients", []):
                hits.extend(_hit_keywords(str(ingredient), forbidden_keywords))
            for sub in meal.get("substitutes", []):
                hits.extend(_hit_keywords(str(sub), forbidden_keywords))
            if hits:
                warnings.append(
                    f"第{day.get('day', 1)}天{meal.get('meal_type', '')}「{meal.get('name', '')}」"
                    f"命中禁忌关键词 {'、'.join(hits)}，已移除"
                )
                continue
            meals.append(meal)
        if not meals:
            meals = [{
                "meal_type": "replacement",
                "name": "清淡软食（白粥/蒸蛋/嫩豆腐）",
                "ingredients": ["大米", "鸡蛋", "嫩豆腐"],
                "portion": "适量",
                "substitutes": [],
                "nutrition_note": "保守替代餐：因原推荐全部违反禁忌自动替换，需营养师确认",
                "warnings": ["原推荐菜品违反饮食禁忌，已自动替换为保守选项"],
            }]
            warnings.append(f"第{day.get('day', 1)}天所有推荐均违反禁忌，已替换为保守软食")
        new_day["meals"] = meals
        cleaned.append(new_day)

    return cleaned, warnings


def has_violation(plan: list[dict], forbidden_keywords: list[str]) -> bool:
    """快速判断 plan 是否存在违规（供单元测试与二次校验）。"""
    if not forbidden_keywords:
        return False
    for day in plan:
        for meal in day.get("meals", []):
            texts = [meal.get("name", ""), *map(str, meal.get("ingredients", [])), *map(str, meal.get("substitutes", []))]
            for text in texts:
                if _hit_keywords(text, forbidden_keywords):
                    return True
    return False


def sanitize_text_input(text: str | None, max_len: int = 500) -> str:
    """用户自由输入的基本清洗（防提示注入的最小措施）。"""
    if not text:
        return ""
    cleaned = re.sub(r"[<>]", "", text)
    return cleaned[:max_len]
