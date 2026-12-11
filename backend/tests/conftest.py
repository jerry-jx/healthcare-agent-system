"""pytest fixtures：临时 SQLite、FakeLLM/FakeEmbedding、图运行时、认证辅助。"""
from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

import pytest

# 测试环境变量（在任何 app 导入之前设置）
_TEST_DIR = tempfile.mkdtemp(prefix="has-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DIR}/test.db"
os.environ["ENVIRONMENT"] = "development"
os.environ["SECRET_KEY"] = "test-secret-key-with-at-least-32-bytes-long"
os.environ["TASK_BROKER"] = "outbox"
os.environ["LLM_API_KEY"] = "test-key"
os.environ["LLM_BASE_URL"] = "http://localhost:1/v1"  # 不可达地址：确保不会真的调用
os.environ["LLM_MODEL"] = "fake-model"
os.environ["EMBEDDING_API_KEY"] = "test-key"
os.environ["EMBEDDING_BASE_URL"] = "http://localhost:1/v1"
os.environ["EMBEDDING_MODEL"] = "fake-embedding"
os.environ["SMTP_HOST"] = ""
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["RATE_LIMIT_LOGIN_PER_MINUTE"] = "10000"
os.environ["RATE_LIMIT_SENSITIVE_PER_MINUTE"] = "10000"


@pytest.fixture(scope="session", autouse=True)
def _setup_db():
    from app.db.base import Base
    from app.db.session import get_engine, reset_engine

    import app.models  # noqa: F401 确保全部模型注册到 metadata

    reset_engine()
    engine = get_engine()
    Base.metadata.create_all(engine)
    yield
    engine.dispose()
    shutil.rmtree(_TEST_DIR, ignore_errors=True)


class FakeLlmResult:
    def __init__(self, content: str) -> None:
        self.content = content
        self.tokens_in = 10
        self.tokens_out = 20
        self.model = "fake-model"
        self.retries = 0


class FakeLlmClient:
    """可编程假 LLM：返回注册的响应或默认 JSON。"""

    def __init__(self) -> None:
        self.configured = True
        self.responses: list[tuple[str, str]] = []  # (匹配子串, 响应)
        self.default = "{}"
        self.calls: list[dict] = []

    def register(self, keyword: str, response: str) -> None:
        self.responses.append((keyword, response))

    async def chat(self, messages, agent="orchestrator", **kwargs) -> FakeLlmResult:
        self.calls.append({"agent": agent, "messages": messages})
        prompt = "".join(m.get("content", "") for m in messages)
        for keyword, response in self.responses:
            if keyword in prompt:
                return FakeLlmResult(response)
        return FakeLlmResult(self.default)

    async def structured(self, schema, system_prompt, user_prompt, agent="orchestrator", **kwargs):
        result = await self.chat(
            [{"role": "system", "content": system_prompt},
             {"role": "user", "content": user_prompt}],
            agent=agent,
        )
        parsed = _parse(schema, result.content)
        if parsed is None:
            from app.core.errors import ExternalServiceError

            raise ExternalServiceError("假模型输出校验失败", code="LLM_INVALID_OUTPUT")
        return parsed, result

    async def stream_chat(self, messages, agent="orchestrator"):
        result = await self.chat(messages, agent=agent)
        text = result.content
        for i in range(0, len(text), 20):
            yield text[i:i + 20]

    async def close(self) -> None:
        pass


def _parse(schema, text: str):
    import json

    try:
        return schema.model_validate_json(text)
    except Exception:  # noqa: BLE001
        try:
            return schema.model_validate(json.loads(text))
        except Exception:  # noqa: BLE001
            return None


@pytest.fixture
def fake_llm(monkeypatch):
    """替换全局 LLM 客户端为可编程假模型。"""
    import app.services.llm_client as llm_module

    fake = FakeLlmClient()
    monkeypatch.setattr(llm_module, "llm_client", lambda: fake)
    yield fake


class FakeEmbeddingClient:
    """确定性假 embedding：基于文本 hash 的伪向量（稳定可重复）。"""

    def __init__(self, dim: int = 64) -> None:
        self.configured = True
        self.dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)

    def _embed_one(self, text: str) -> list[float]:
        import hashlib

        import math

        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vec = []
        for i in range(self.dim):
            b = digest[(i * 3) % len(digest)] / 255.0
            vec.append(math.sin(b * math.pi * 2))
        return vec

    async def close(self) -> None:
        pass


@pytest.fixture
def fake_embedding(monkeypatch):
    import app.services.embedding_client as emb_module

    fake = FakeEmbeddingClient()
    monkeypatch.setattr(emb_module, "embedding_client", lambda: fake)
    yield fake


@pytest.fixture(scope="session", autouse=True)
async def graph_runtime_started():
    from app.agents.graph import graph_runtime

    # 每个测试会话使用独立的检查点数据库，避免与开发/其它会话的并发写锁冲突
    import os as _os
    checkpoint_path = f"{_TEST_DIR}/checkpoints.db"
    _os.environ["CHECKPOINT_DB_PATH"] = checkpoint_path
    runtime = graph_runtime()
    await runtime.start()
    yield runtime
    await runtime.stop()


@pytest.fixture(scope="session")
def seed_data(_setup_db):
    """一次性 seed 基础数据：机构、用户、规则、老人。"""
    from datetime import UTC, datetime

    from app.core.security import hash_password
    from app.db.session import db_session
    from app.models import Elder, FamilyContact, Organization, RiskRuleVersion, User
    from app.services.default_rules import DEFAULT_RULES_DICT

    with db_session() as session:
        org = Organization(name="测试机构A", code="org-a")
        session.add(org)
        org_b = Organization(name="测试机构B", code="org-b")
        session.add(org_b)
        session.flush()

        users = {}
        for username, role, password in [
            ("admin_a", "ORG_ADMIN", "Admin@123456"),
            ("care_a", "CAREGIVER", "Care@123456"),
            ("fam_a", "FAMILY", "Family@123456"),
            ("aud_a", "AUDITOR", "Audit@123456"),
            ("care_b", "CAREGIVER", "Care@123456"),  # 机构B，用于隔离测试
        ]:
            user = User(
                org_id=org.id if not username.endswith("_b") else org_b.id,
                username=username, display_name=username, role=role,
                password_hash=hash_password(password), must_change_password=False,
            )
            session.add(user)
            session.flush()
            users[username] = user

        session.add(RiskRuleVersion(
            org_id=org.id, version_no=1, rules=DEFAULT_RULES_DICT,
            status="active", remark="仅用于软件演示，非临床标准。",
            activated_at=datetime.now(UTC),
        ))
        session.add(RiskRuleVersion(
            org_id=org_b.id, version_no=1, rules=DEFAULT_RULES_DICT,
            status="active", remark="仅用于软件演示，非临床标准。",
            activated_at=datetime.now(UTC),
        ))

        elder_a = Elder(
            org_id=org.id, elder_no="T-001", name="测试老人甲", gender="male",
            birth_date=datetime(1945, 1, 1).date(), room_no="101", status="active",
            chronic_conditions=["高血压"], allergies=["海鲜"],
            dietary_restrictions=["糖尿病饮食"], swallowing_risk="low",
            public_summary="测试摘要", created_by=users["care_a"].id,
        )
        elder_high = Elder(
            org_id=org.id, elder_no="T-002", name="测试老人乙", gender="female",
            birth_date=datetime(1940, 1, 1).date(), room_no="102", status="active",
            chronic_conditions=[], allergies=[], dietary_restrictions=[],
            swallowing_risk="none", created_by=users["care_a"].id,
        )
        elder_b = Elder(
            org_id=org_b.id, elder_no="T-B01", name="机构B老人", gender="male",
            birth_date=datetime(1950, 1, 1).date(), room_no="B101", status="active",
            created_by=users["care_b"].id,
        )
        session.add_all([elder_a, elder_high, elder_b])
        session.flush()
        session.add(FamilyContact(
            org_id=org.id, elder_id=elder_high.id, name="家属丙", relation="son",
            email="fam@example.com", priority=1, enabled=True, channels=["email"],
        ))
        session.add(FamilyContact(
            org_id=org.id, elder_id=elder_high.id, name="家属丁", relation="daughter",
            email="fam2@example.com", priority=2, enabled=True,
            channels=["email", "webhook"], webhook_url="https://example.com/hook",
        ))
        session.flush()

        return {
            "org_id": org.id,
            "org_b_id": org_b.id,
            "users": {k: u.id for k, u in users.items()},
            "elder_a": elder_a.id,
            "elder_high": elder_high.id,
            "elder_b": elder_b.id,
        }


@pytest.fixture
async def client():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def login_token(client, username: str, password: str) -> str:
    resp = await client.post("/api/v1/auth/login", json={
        "username": username, "password": password,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
