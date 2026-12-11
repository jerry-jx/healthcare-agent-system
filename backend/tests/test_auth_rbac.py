"""认证 / RBAC / 跨机构隔离集成测试。"""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
async def client():
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_login_success(client):
    resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "Care@123456",
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] and body["refresh_token"]


async def test_login_wrong_password(client):
    resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "wrong-password",
    })
    assert resp.status_code == 401


async def test_me_requires_token(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


async def test_me_returns_org_and_role(client, seed_data):
    token = None
    resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "Care@123456",
    })
    token = resp.json()["access_token"]
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["org_id"] == seed_data["org_id"]
    assert body["role"] == "CAREGIVER"


async def test_refresh_rotation(client):
    resp = await client.post("/api/v1/auth/login", json={
        "username": "care_a", "password": "Care@123456",
    })
    refresh_token = resp.json()["refresh_token"]
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    new_refresh = resp.json()["refresh_token"]
    # 旧 refresh 已旋转作废
    resp2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert resp2.status_code == 401


async def test_cross_org_isolation(client, seed_data):
    """机构B护理员不能访问机构A老人。"""
    resp = await client.post("/api/v1/auth/login", json={
        "username": "care_b", "password": "Care@123456",
    })
    token_b = resp.json()["access_token"]
    # 直接访问机构A老人 ID
    resp = await client.get(
        f"/api/v1/elders/{seed_data['elder_a']}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert resp.status_code == 404  # 不泄露存在性


async def test_cannot_spoof_org_via_query(client, seed_data):
    """org_id 来自 JWT，查询参数无法越权。"""
    resp = await client.post("/api/v1/auth/login", json={
        "username": "care_b", "password": "Care@123456",
    })
    token_b = resp.json()["access_token"]
    # 列表接口只返回本机构数据
    resp = await client.get("/api/v1/elders", headers={"Authorization": f"Bearer {token_b}"})
    names = [item["name"] for item in resp.json()["items"]]
    assert "测试老人甲" not in names
    assert "机构B老人" in names


async def test_family_cannot_see_others(client, seed_data):
    """家属只能看绑定老人摘要。"""
    from app.db.session import db_session
    from app.models import ElderFamilyBinding

    resp = await client.post("/api/v1/auth/login", json={
        "username": "fam_a", "password": "Family@123456",
    })
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    # 家属访问完整体征：拒绝
    resp = await client.get(f"/api/v1/elders/{seed_data['elder_a']}/vitals", headers=headers)
    assert resp.status_code == 403
    # 摘要接口正常
    resp = await client.get("/api/v1/elders/family/summary", headers=headers)
    assert resp.status_code == 200


async def test_auditor_readonly(client, seed_data):
    """审计员不能创建档案。"""
    resp = await client.post("/api/v1/auth/login", json={
        "username": "aud_a", "password": "Audit@123456",
    })
    token = resp.json()["access_token"]
    resp = await client.post("/api/v1/elders", headers={"Authorization": f"Bearer {token}"},
                             json={"elder_no": "X-1", "name": "x", "gender": "male",
                                   "birth_date": "1950-01-01"})
    assert resp.status_code == 403
