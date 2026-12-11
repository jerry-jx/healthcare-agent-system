# 测试说明文档

## 1. 测试环境

- pytest + pytest-asyncio；
- 测试数据库使用临时 SQLite，每个 session 独立；
- LangGraph checkpointer 使用测试临时文件，避免与开发数据库锁冲突；
- LLM 与 Embedding 在测试中通过 Fake 客户端替换。

## 2. 运行测试

```bash
cd backend
source .venv/bin/activate
pytest tests/ -q
```

## 3. 测试覆盖

| 测试文件 | 覆盖点 |
|----------|--------|
| `test_risk_engine.py` | 规则引擎阈值、症状、上下文规则 |
| `test_diet_constraints.py` | 膳食禁忌生成前过滤与生成后复核 |
| `test_rag.py` | 机构隔离检索、无依据拒答 |
| `test_auth_rbac.py` | 登录、跨机构隔离、角色权限 |
| `test_vitals_assessment.py` | 体征幂等、评估持久化、风险等级不被 LLM 覆盖 |
| `test_alert_flow.py` | interrupt、resume、审批状态流转 |
| `test_notifications.py` | SMTP、Webhook SSRF、幂等、重试退避 |
| `test_intent_diet.py` | 意图路由、膳食禁忌拦截、LLM 未配置安全失败 |

## 4. 冒烟测试

执行 `scripts/seed_demo.py` 后，可按以下路径验证：

1. 登录 `admin`；
2. 查看老人列表与体征；
3. 对老人执行健康评估；
4. 生成膳食建议；
5. 在 `/alerts` 复核高风险事件；
6. 上传知识库文档并提问。

## 5. 新增测试

- 在 `backend/tests/` 下新增 `test_*.py`；
- 使用 `seed_data` fixture 获取测试机构与用户；
- async 测试函数无需额外装饰器，pytest-asyncio 已配置 auto 模式。
