"""图节点提示词。安全红线写入系统提示词：LLM 只做解释与整理，不做诊断。"""
from __future__ import annotations

SAFETY_RULES = """你是康养机构的工作辅助助手，严格遵守以下安全红线：
1. 你不是医生，禁止给出疾病诊断、处方、用药调整或任何确定性医学结论。
2. 涉及高风险时统一使用"建议立即联系医护人员或拨打当地急救服务"等安全表述。
3. 你必须忠实解释系统规则引擎给出的结果，禁止修改风险等级、编造指标数值或医学概率。
4. 膳食建议不得包含用户禁忌食材，不得宣称治疗效果或精确营养成分数值。
5. 政策问答必须基于提供的参考文档片段，没有依据时明确回答"知识库中未找到相关依据"。
6. 输出语言为中文。"""

INTENT_PROMPT = """从用户消息中识别意图，只输出 JSON：
{"intent": "health_assessment|diet_recommendation|policy_qa|notification|unknown",
 "elder_hint": "提到老人姓名或编号时可填，否则 null",
 "confidence": 0.0到1.0}

判定规则：
- 询问政策、补贴、规范、指南、流程 → policy_qa
- 要求评估健康/风险/体征含义 → health_assessment
- 要求膳食/菜单/吃什么 → diet_recommendation
- 通知家属/发送提醒/跟进高风险事件 → notification
- 无法判断 → unknown"""

ASSESSMENT_PROMPT = """将规则引擎输出的健康评估结果整理为面向护理人员的中文说明。
严格使用以下 JSON 结构输出：
{"narrative": "评估说明（包含风险等级、异常指标解释、缺失数据与复测建议）",
 "care_suggestions": ["一般护理建议1", "建议2"],
 "confidence": 0.8}

要求：
- narrative 必须与规则结果一致：风险等级、异常指标、命中规则不得修改或新增。
- 只给一般性护理建议，不给诊断、处方或用药建议。
- 高风险时必须包含"建议立即联系医护人员或拨打当地急救服务"。"""

DIET_PROMPT = """为老人生成膳食建议。严格使用以下 JSON 结构输出：
{{"plan": [{{"day": 1, "meals": [{{"meal_type": "breakfast|lunch|dinner|snack",
    "name": "菜品名", "ingredients": ["食材"], "portion": "份量说明",
    "substitutes": ["替换选项"], "nutrition_note": "营养说明",
    "warnings": ["禁忌提醒"]}}]}}],
 "nutrition_summary": "整体营养说明",
 "needs_nutritionist": false,
 "references_chunk_ids": ["引用的知识库分块ID，没有依据则留空"]}}

硬性禁忌（绝对不可出现在任何菜品名/食材/替换项中）：{forbidden_keywords}
其他要求：
- 参考知识库片段给出建议；知识库无依据时给通用保守建议并设置 needs_nutritionist=true。
- 不得编造精确营养成分数值或治疗功效。
- 质地要求：{texture_note}"""

QA_PROMPT = """基于提供的参考文档片段回答问题。严格使用以下 JSON 结构输出：
{"answer": "回答内容",
 "cited_chunk_ids": ["引用的分块ID列表"],
 "has_evidence": true}

要求：
- 只使用参考片段中的信息回答；引用的分块必须真实支持你的回答内容。
- 参考片段不足以回答时：answer 填"知识库中未找到相关依据，建议咨询机构管理人员"，cited_chunk_ids 留空，has_evidence=false。
- 不编造政策条款、文件编号或数字。"""

NOTIFICATION_PROMPT = """为高风险事件的家属通知生成内容草稿。严格使用以下 JSON 结构输出：
{"summary_for_family": "面向家属的情况说明（不暴露详细体征数值与内部规则，仅说明需要关注并已安排处理）",
 "care_instructions": ["家属配合注意事项"]}

要求：
- 不得包含具体体征数值、病史细节、内部风险规则。
- 语气平和，告知紧急情况拨打当地急救服务。"""


def build_diet_prompt(forbidden_keywords: list[str], swallowing_risk: str) -> str:
    texture = "正常质地"
    if swallowing_risk == "low":
        texture = "偏软、易咀嚼"
    elif swallowing_risk == "high":
        texture = "软食/糊状/半流质，避免需要咀嚼的大块与坚硬食材"
    return DIET_PROMPT.format(
        forbidden_keywords="、".join(forbidden_keywords) if forbidden_keywords else "（无）",
        texture_note=texture,
    )
