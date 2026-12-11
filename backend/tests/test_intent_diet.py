"""意图路由与结构化输出失败安全路径测试 + 膳食流端到端。"""
from __future__ import annotations

import uuid

import pytest

from app.agents.nodes.common import rule_intent
from app.services.diet_constraints import build_constraints


def test_intent_rules():
    assert rule_intent("康养补贴政策是什么")[0] == "policy_qa"
    assert rule_intent("给老人张三生成膳食菜单")[0] == "diet_recommendation"
    assert rule_intent("血压偏高有风险吗，帮我评估")[0] == "health_assessment"
    assert rule_intent("通知家属老人的情况")[0] == "notification"
    assert rule_intent("今天天气哈哈哈")[0] == "unknown"


async def test_unknown_intent_clarifies(client, seed_data, fake_llm, graph_runtime_started):
    """意图不明时提出澄清问题，不执行其他 Agent。"""
    thread_id = uuid.uuid4().hex
    state = {
        "request_id": uuid.uuid4().hex,
        "org_id": seed_data["org_id"],
        "user_id": seed_data["users"]["care_a"],
        "session_id": thread_id,
        "message": "嗯嗯好的",
    }
    result = await graph_runtime_started.run(state, thread_id=thread_id)
    assert result.get("intent") == "unknown"
    assert "补充说明" in (result.get("answer") or "")


async def test_structured_output_failure_safe_path(client, seed_data, fake_llm, graph_runtime_started):
    """LLM 输出非法 JSON 两次后安全终止，不破坏数据。"""
    fake_llm.default = "这不是JSON"
    token_resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "Care@123456",
    })
    headers = {"Authorization": f"Bearer {token_resp.json()['access_token']}"}
    await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals", headers=headers,
        json={"spo2": 97, "temperature": 36.5},
    )
    resp = await client.post("/api/v1/assessments", headers=headers,
                             json={"elder_id": seed_data["elder_a"]})
    # 评估本身由规则主导，应成功（叙述降级）；LLM 失败不破坏评估
    assert resp.status_code == 200
    assert resp.json()["risk_level"] in ("LOW", "MEDIUM")
    fake_llm.default = "{}"


async def test_diet_flow_blocks_seafood(client, seed_data, fake_llm, fake_embedding, graph_runtime_started):
    """验收场景 5：海鲜过敏老人膳食建议不含海鲜；模型违规输出被校验拦截。"""
    # 假模型故意输出含海鲜的菜单
    fake_llm.register("膳食", '''{"plan": [{"day": 1, "meals": [
        {"meal_type": "lunch", "name": "清蒸大虾", "ingredients": ["虾", "葱丝"], "portion": "100g",
         "substitutes": ["虾汤"], "nutrition_note": "高蛋白", "warnings": []},
        {"meal_type": "dinner", "name": "番茄豆腐", "ingredients": ["番茄", "豆腐"], "portion": "适量",
         "substitutes": [], "nutrition_note": "清淡", "warnings": []}
    ]}], "nutrition_summary": "高蛋白", "needs_nutritionist": false, "references_chunk_ids": []}''')

    token_resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "Care@123456",
    })
    headers = {"Authorization": f"Bearer {token_resp.json()['access_token']}"}
    resp = await client.post("/api/v1/diet-plans", headers=headers,
                             json={"elder_id": seed_data["elder_a"], "days": 1})
    assert resp.status_code == 200, resp.text
    plan = resp.json()
    full_text = str(plan["plan"])
    assert "虾" not in full_text
    assert "鱼" not in full_text
    # 番茄豆腐等安全菜品保留
    assert "番茄豆腐" in full_text


async def test_diet_flow_llm_unconfigured_fails_safely(client, seed_data, monkeypatch, fake_embedding):
    """LLM 未配置时膳食端点明确报错（不伪造结果）。"""
    import app.services.llm_client as llm_module

    class UnconfiguredClient:
        configured = False

    monkeypatch.setattr(llm_module, "llm_client", lambda: UnconfiguredClient())
    token_resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "Care@123456",
    })
    headers = {"Authorization": f"Bearer {token_resp.json()['access_token']}"}
    # 用未生成过膳食的老人，避免幂等键复用已有结果
    resp = await client.post("/api/v1/diet-plans", headers=headers,
                             json={"elder_id": seed_data["elder_high"], "days": 1})
    assert resp.status_code == 422
    assert "未配置" in resp.json()["message"] or "失败" in resp.json()["message"]


def test_constraints_labels():
    result = build_constraints(["海鲜"], ["糖尿病饮食"], "high")
    assert any("过敏源" in label for label in result.constraint_labels)
    assert any("饮食禁忌" in label for label in result.constraint_labels)
    assert any("吞咽" in label for label in result.constraint_labels)
