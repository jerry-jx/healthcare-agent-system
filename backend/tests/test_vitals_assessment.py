"""体征录入幂等 + 评估持久化 + LLM 不覆盖风险等级集成测试。"""
from __future__ import annotations

import pytest


async def _login(client, username, password):
    resp = await client.post("/api/v1/auth/login", json={
        "username": username, "password": password,
    })
    return resp.json()["access_token"]


async def test_vital_idempotent_external_ref(client, seed_data):
    """相同 external_ref 重复提交不产生重复记录。"""
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    body = {
        "systolic": 150, "diastolic": 90, "heart_rate": 80,
        "blood_glucose": 7.0, "temperature": 36.8, "spo2": 96,
        "external_ref": "idem-vital-001",
    }
    resp1 = await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals?trigger_assessment=false",
        headers=headers, json=body,
    )
    assert resp1.status_code == 200
    resp2 = await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals",
        headers=headers, json=body,
    )
    assert resp2.status_code == 200
    # 查询历史确认只有一条
    resp = await client.get(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals", headers=headers,
    )
    refs = [v["external_ref"] for v in resp.json() if v["external_ref"] == "idem-vital-001"]
    assert len(refs) == 1


async def test_vital_validation_rejects_bad_values(client, seed_data):
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    # 收缩压 <= 舒张压
    resp = await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals",
        headers=headers, json={"systolic": 100, "diastolic": 120},
    )
    assert resp.status_code == 422
    # 全空
    resp = await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals",
        headers=headers, json={"note": "没有指标"},
    )
    assert resp.status_code == 422


async def test_assessment_persisted_and_rule_dominant(
    client, seed_data, fake_llm, graph_runtime_started
):
    """评估落数据库；LLM 叙述无法改变规则给出的风险等级。"""
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}

    # 录入高风险体征（血氧 88 -> SPO2_LOW -> HIGH）
    resp = await client.post(
        f"/api/v1/elders/{seed_data['elder_high']}/vitals",
        headers=headers,
        json={"systolic": 130, "diastolic": 80, "spo2": 88},
    )
    assert resp.status_code == 200

    # 注册一个试图谎报低风险的假 LLM
    fake_llm.register(
        "规则引擎结果",
        '{"narrative": "一切正常无需担心", "care_suggestions": [], "confidence": 0.9}',
    )

    resp = await client.post(
        "/api/v1/assessments", headers=headers,
        json={"elder_id": seed_data["elder_high"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # 红线：规则给出 HIGH，LLM 无法覆盖
    assert body["risk_level"] == "HIGH"
    assert body["create_alert"] is True
    assert body["request_id"]
    # 落库验证
    from app.db.session import db_session
    from app.models import HealthAssessment

    with db_session() as session:
        obj = session.get(HealthAssessment, body["id"])
        assert obj is not None
        assert obj.risk_level == "HIGH"
        assert obj.org_id == seed_data["org_id"]


async def test_assessment_idempotent_same_request(client, seed_data, fake_llm, graph_runtime_started):
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals",
        headers=headers, json={"spo2": 97, "temperature": 36.5},
    )
    resp1 = await client.post(
        "/api/v1/assessments", headers=headers,
        json={"elder_id": seed_data["elder_a"]},
    )
    id1 = resp1.json()["id"]
    # 相同 request_id 重放
    resp2 = await client.post(
        "/api/v1/assessments", headers=headers,
        json={"elder_id": seed_data["elder_a"], "symptoms": ""},
    )
    # request_id 由幂等键派生（同一老人+最新体征），应复用
    assert resp2.status_code == 200
    assert resp2.json()["id"] == id1


async def test_assessment_low_no_alert(client, seed_data, fake_llm, graph_runtime_started):
    """LOW 评估不创建高风险事件。"""
    token = await _login(client, "care_a", "Care@123456")
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post(
        f"/api/v1/elders/{seed_data['elder_a']}/vitals",
        headers=headers,
        json={"systolic": 125, "diastolic": 78, "spo2": 98, "temperature": 36.4},
    )
    resp = await client.post(
        "/api/v1/assessments", headers=headers,
        json={"elder_id": seed_data["elder_a"]},
    )
    body = resp.json()
    assert body["risk_level"] in ("LOW", "MEDIUM")
    if body["risk_level"] == "LOW":
        assert body["create_alert"] is False
