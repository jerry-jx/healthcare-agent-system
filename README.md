# 康养智能体系统（Healthcare Agent System）

基于 LangGraph 的非诊断型康养服务工作辅助系统。系统通过确定性风险规则引擎主导评估、RAG 知识增强问答、LangGraph interrupt 人工审批高风险事件，并提供膳食建议、通知触达等能力。所有 AI 能力均走在线 API，不本地部署模型。

## 技术栈

- **后端**：Python 3.11、FastAPI、SQLAlchemy 2.0、Alembic、Pydantic v2、LangGraph
- **数据库**：SQLite（开发/测试）、PostgreSQL + pgvector（生产）
- **缓存/队列**：Redis（生产）、内存降级（开发）
- **前端**：React 18、TypeScript、Vite、Tailwind CSS、Zustand
- **部署**：Docker Compose、Nginx、Celery Worker
- **测试**：pytest、pytest-asyncio、Fake LLM / Embedding

## 快速开始

```bash
# 1. 复制环境变量并填写 LLM/Embedding 等密钥
cp .env.example .env

# 2. 安装依赖
make install

# 3. 执行数据库迁移与演示数据
make migrate
make seed

# 4. 启动后端
make backend

# 5. 另起终端启动前端
make frontend
```

前端默认地址 http://localhost:5173，后端 API 文档 http://localhost:8000/docs。

## 演示账号

运行 `make seed` 后可用以下账号登录：

| 账号 | 角色 | 说明 |
|------|------|------|
| `admin` / `Admin123!` | ADMIN | 机构管理员 |
| `nurse_a1` / `Nurse123!` | NURSE | 机构 A 护理员 |
| `doctor_a1` / `Doctor123!` | DOCTOR | 机构 A 医生 |
| `auditor` / `Auditor123!` | AUDITOR | 审计员（只读） |

## Docker Compose 部署

```bash
# 构建并启动全部服务
docker compose up -d --build

# 查看日志
docker compose logs -f backend

# 停止
docker compose down
```

## 目录结构

```
healthcare-agent-system/
├── backend/            # FastAPI 后端
│   ├── app/            # 应用代码
│   ├── alembic/        # 数据库迁移
│   ├── scripts/        # seed 脚本
│   └── tests/          # 测试套件
├── frontend/           # React 前端
├── deploy/             # Docker、Nginx 配置
├── docs/               # 项目文档
├── docker-compose.yml
├── Makefile
└── .env.example
```

## 测试

```bash
make test
```

## 医疗安全红线

- 本系统**不做疾病诊断**、**不开具处方**、**不调整用药**。
- 高风险事件必须经过人工复核（LangGraph interrupt）后才能发出通知。
- 膳食建议基于明确禁忌做生成前过滤与生成后复核，异常时自动要求营养师确认。
